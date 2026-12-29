"""Verify durable pickup, commit boundaries and completion with a real installer context."""

from contextlib import asynccontextmanager
from copy import deepcopy
from dataclasses import replace
from datetime import timedelta
from unittest.mock import AsyncMock

import pytest
from maxitor.core.plugins.actions.run_plugin_removal_action import RunPluginRemovalAction, RunPluginRemovalParams
from maxitor.core.plugins.actions.take_up_removals_action import TakeUpRemovalsAction, TakeUpRemovalsParams
from maxitor.core.plugins.entities import PluginCoreEntity
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY
from maxitor.plugin_installer.installer_context import installer_context
from maxitor.plugin_installer.settings import InstallerSettings
from maxitor_plugin_sdk.events.machine import EventMachine

from aoa.action_machine.exceptions.handle_error import HandleError
from tests.fakes import KeptLogger
from tests.test_plugin_removal_batches import Accepted


class Worker(Accepted):
    def __init__(self):
        super().__init__()
        self.log = KeptLogger()
        self.machine = EventMachine(sinks=[self.log]).machine
        self.ctx = installer_context(InstallerSettings(dsn="postgresql://unused", removal_batch_size=3, removal_pause_ms=7))
        self.held = self.active = self.busy = False
        self.commits = []
        self.failure = ""
        self.counts = {key: 1 for key in self.counts}
        self.counts["sample_1_0_0", "items_versions"] = 4
        self.registry.removal_claim = self.claim
        self.registry.claim_transaction = self.work
        self.registry.removal_candidates = AsyncMock(side_effect=lambda: [self.history[-1]])
        self.registry.removal_passports = AsyncMock(return_value=[
            PluginCoreEntity.partial(id=str(self.target.plugin), passport_id=self.target.passport_id),
        ])
        self.registry.lock_removal.side_effect = self.lock
        self.registry.record_removal = self.record
        self.connections[REGISTRY] = self.registry

    async def lock(self, organization):
        assert self.active and self.held and organization == self.target.organization
        return self.start + timedelta(hours=len(self.history))

    async def record(self, target, at, operation, *, complete=False):
        assert self.active and target == self.target
        assert self.interval(target.release, "removed" if complete else "removing", operation) == at

    @asynccontextmanager
    async def claim(self, organization, plugin):
        assert not self.held
        if self.busy:
            yield None
            return
        self.held = True
        try:
            yield self.registry
        finally:
            self.held = False

    @asynccontextmanager
    async def work(self):
        assert self.held and not self.active
        self.active = True
        before = deepcopy(self.history)
        try:
            async with self.transaction():
                yield
                operation = self.history[-1].operation
                if self.failure == "final" and operation == "CompletePluginRemovalAction":
                    raise RuntimeError("final")
                if self.failure == "batch" and sum(self.counts.values()) == 3:
                    raise RuntimeError("batch")
                self.commits.append((operation, sum(self.counts.values())))
        except BaseException:
            self.history[:] = before
            self.registry.removal_installation.return_value = self.history[-1]
            raise
        finally:
            self.active = False
        if self.failure == "pickup":
            raise RuntimeError("pickup")

    async def run(self, target=None):
        answer = await self.machine.run(self.ctx, RunPluginRemovalAction(), RunPluginRemovalParams(
            target=target or self.target,
        ), self.connections)
        return answer.outcome


@pytest.fixture
async def worker():
    instance = Worker()
    await instance.accept()
    return instance


async def test_busy_or_stale_claim_does_not_change_the_installation(worker):
    store = worker.registry
    scan = await worker.machine.run(worker.ctx, TakeUpRemovalsAction(), TakeUpRemovalsParams(), {REGISTRY: store})
    assert scan.targets == (worker.target,)
    worker.busy = True
    assert await worker.run() == "busy"
    worker.busy = False
    from uuid import uuid4

    assert await worker.run(replace(worker.target, installation=uuid4())) == "stale"
    assert worker.history[-1].operation == "RemovePluginAction"
    assert not worker.held and not worker.active and not worker.log.events()


@pytest.mark.parametrize("failure", ["pickup", "batch", "final"])
async def test_resume_only_after_a_durable_pickup_and_finish_once(worker, failure):
    worker.failure = failure
    with pytest.raises((RuntimeError, HandleError)):
        await worker.run()
    assert not worker.held and not worker.active
    assert sum(worker.counts.values()) == (0 if failure == "final" else 6)
    assert worker.history[-1].operation == "RemovalPickup"
    assert not worker.log.events()
    worker.failure = ""
    assert await worker.run() == "removed"
    assert await worker.run() == "stale"
    assert [row.operation for row in worker.history[-4:]] == [
        "RemovePluginAction", "RemovalPickup", "RemovalTakeover", "CompletePluginRemovalAction",
    ]
    assert worker.history[-4].author.id == worker.author
    assert not any(row.author for row in worker.history[-3:])
    assert worker.log.events() == ["PluginRemovalResumedEvent", "PluginRemovedEvent"]
    for row, (_, event) in zip(worker.history[-2:], worker.log.lines, strict=True):
        assert event.organization_id == str(worker.target.organization)
        assert event.installation_id == str(worker.target.installation)
        assert event.passport_id == worker.target.passport_id
        assert event.occurred_at == row.valid_from_at.isoformat()
    assert not any(worker.counts.values())


async def test_configured_pause_follows_each_nonempty_commit_and_unlocked_transactions(worker, monkeypatch):
    from maxitor.core.plugins.actions import run_plugin_removal_action as run

    pauses = []

    async def pause(seconds):
        assert worker.held and not worker.active
        pauses.append((seconds, worker.commits[-1][1]))

    monkeypatch.setattr(run, "sleep", pause)
    assert await worker.run() == "removed"
    assert pauses == [(0.007, 3), (0.007, 2), (0.007, 1), (0.007, 0)]
    assert worker.log.events() == ["PluginRemovedEvent"]
    assert worker.commits[-2:] == [("RemovalPickup", 0), ("CompletePluginRemovalAction", 0)]


@pytest.mark.parametrize("missing", ["empty", "wrong_hash", "wrong_author"])
async def test_worker_holds_on_uncertain_evidence_without_any_deletion(worker, missing):
    scopes = worker.registry.removal_scopes.return_value
    if missing == "empty":
        scopes.clear()
    elif missing == "wrong_hash":
        scopes[-1] = scopes[-1].model_copy(update={"layout_digest": "0" * 64})
    else:
        worker.history[-1] = worker.history[-1].model_copy(update={"author": None})
    with pytest.raises((ValueError, HandleError)):
        await worker.run()
    assert not worker.held and not worker.active
    worker.registry.delete_removal_rows.assert_not_called()
    assert not worker.log.events()
    assert worker.history[-1].state.current_state == "removing"


async def test_one_record_discovered_in_final_verification_requires_another_batch(worker):
    original = worker.registry.has_removal_rows.side_effect
    inserted = False

    def probe(org, table):
        nonlocal inserted
        if not inserted and worker.commits and worker.commits[-2:] == [("RemovalPickup", 0), ("RemovalPickup", 0)]:
            inserted = True
            worker.counts[table.namespace, table.id] = 1
        return original(org, table)

    worker.registry.has_removal_rows.side_effect = probe
    assert await worker.run() == "removed"
    assert inserted and not any(worker.counts.values())
    assert worker.log.events() == ["PluginRemovedEvent"]


@pytest.mark.parametrize("offline", [False, True])
async def test_core_event_export_after_commit_does_not_control_the_terminal_record(worker, offline):
    from maxitor_plugin_sdk.events.export import export_graph
    from maxitor_plugin_sdk.events.maxitor_event_logger import MaxitorEventLogger
    from maxitor_plugin_sdk.events.projection import project

    from aoa.action_machine.graph.node_graph_coordinator_factory import create_node_graph_coordinator

    graph = export_graph(create_node_graph_coordinator(), writer="core", events={}, capture=True)
    contract = project(graph, "4.27.0")
    published = []

    async def write(row):
        assert not worker.active and worker.history[-1].state.current_state == "removed"
        if offline:
            raise OSError("intake unavailable")
        published.append(row)

    observer = MaxitorEventLogger(contract, write)
    worker.machine = EventMachine(sinks=[observer, worker.log]).machine
    assert await worker.run() == "removed"
    assert await worker.run() == "stale"
    assert worker.history[-1].state.current_state == "removed"
    if offline:
        assert not published and observer.health.sample()["failures"] == {"write_failed": 1}
    else:
        fact, = published
        assert fact["event"] == "PluginRemovedEvent" and fact["organization_id"] == str(worker.target.organization)
        # Core facts outside the public offers are metadata-only at the intake boundary.
        assert fact["metadata_only"] and "fields" not in fact
    (_, event), = worker.log.lines
    assert event.installation_id == str(worker.target.installation)
    assert event.occurred_at == worker.history[-1].valid_from_at.isoformat()
    assert event.passport_id == worker.target.passport_id
