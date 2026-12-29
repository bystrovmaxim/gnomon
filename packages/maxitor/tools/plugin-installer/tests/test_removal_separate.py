"""Recovery of independent reference stores across refusal, reply loss and restart."""

from typing import Literal
from uuid import uuid4

import pytest
from maxitor.plugin_installer.loop import INSTALLER


@pytest.fixture
def separate_pair(monkeypatch, tmp_path):
    """Use real private messages, deployment files and hold recovery with deterministic store boundaries."""
    from contextlib import asynccontextmanager
    from datetime import UTC, datetime
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, Mock

    from maxitor.core.plugins.actions.inspect_removal_scope_action import (
        InspectRemovalScopeAction,
        InspectRemovalScopeParams,
        InspectRemovalScopeResult,
    )
    from maxitor.core.plugins.removal_inspection_controller import RemovalInspectionController
    from maxitor.core.plugins.removal_reference_binding import RemovalReferenceBinding
    from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
    from maxitor.core.plugins.storage.plugin_runtime_storage import PluginRuntimeStorage
    from maxitor.core.plugins.storage.wheel_storage import WHEELS_CONNECTION_KEY, WheelStorage
    from maxitor.core.plugins.verified_removal_release import VerifiedRemovalRelease
    from maxitor.plugin_installer.reference_backend import ReferenceBackend
    from maxitor.plugin_installer.removal_inspection import removal_listener
    from maxitor_plugin_sdk.references.reference_inventory import ReferenceInventory
    from maxitor_plugin_sdk.references.reference_participant import ReferenceParticipant

    organization, operation = uuid4(), uuid4()
    ids = sorted((uuid4(), uuid4()))
    roles: tuple[Literal["owner", "consumer"], ...] = ("owner", "consumer")
    parties = tuple(
        ReferenceParticipant(organization, identity, uuid4(), digest * 64, datetime.now(UTC), (role,))
        for identity, digest, role in zip(ids, ("a", "b"), roles, strict=True)
    )
    request = InspectRemovalScopeParams(
        operation_id=operation, organization=organization, installation=ids[1],
        release=parties[1].release_id, participants=tuple(reversed(ids)), guard_pid=73,
    )
    state = SimpleNamespace(accepted=False, caller=True, owned=False, snapshot=False, lost=False, calls=[], request=request)
    gates = {party: SimpleNamespace(
        state=SimpleNamespace(current_state="open"), maintenance_operation_id=None, admission_epoch=1,
    ) for party in parties}

    async def gate(self, party):
        assert not state.snapshot and self.release == party.release_id and self.digest == party.digest
        return gates[party]

    async def reserve(self, scope):
        assert state.caller and not state.snapshot
        local = await self.gate(scope.participant)
        assert local.admission_epoch == scope.epoch and local.state.current_state == "open"
        local.state.current_state = "held"
        local.maintenance_operation_id = scope.operation_id
        local.admission_epoch += 1
        state.calls.append(("hold", scope.participant.installation_id))
        if state.lost and scope.participant == parties[1]:
            raise ConnectionError("lost acknowledgement")
        return local.admission_epoch

    async def resume(self, scope):
        assert state.owned or (state.caller and state.lost)
        local = await self.gate(scope.participant)
        assert (local.maintenance_operation_id, local.admission_epoch) == (scope.operation_id, scope.epoch)
        local.state.current_state = "open"
        local.maintenance_operation_id = None
        local.admission_epoch += 1
        state.calls.append(("resume", scope.participant.installation_id))

    async def inspect(self, scope, *, observation=False, guard_pid=None):
        local = await self.gate(scope.participant)
        assert (local.state.current_state == "open") == observation
        return ReferenceInventory(scope.participant, scope.epoch, scope.operation_id, history="e" * 64)

    monkeypatch.setattr(ReferenceBackend, "gate", gate)
    monkeypatch.setattr(ReferenceBackend, "reserve", reserve)
    monkeypatch.setattr(ReferenceBackend, "resume", resume)
    monkeypatch.setattr(ReferenceBackend, "inspect", inspect)

    @asynccontextmanager
    async def snapshot():
        assert not state.snapshot
        state.snapshot = True
        try:
            yield
        finally:
            state.snapshot = False

    @asynccontextmanager
    async def session(org, operation_id, keys):
        assert org == organization and operation_id == operation and set(keys) <= set(ids)
        if state.caller:
            raise TimeoutError("the core still holds the registry session")
        state.owned = True
        try:
            yield store
        finally:
            state.owned = False

    async def verify(org, operation_id, keys, pid):
        if not state.caller or (org, operation_id, keys, pid) != (organization, operation, request.participants, 73):
            raise ValueError("unverified guard")

    async def installation(org, identity):
        assert state.owned and state.snapshot and org == organization
        party = parties[ids.index(identity)]
        return SimpleNamespace(
            plugin_id=identity, plugin_version_id=str(party.release_id), created_at=party.period, updated_at=None,
            state=SimpleNamespace(current_state="removing" if state.accepted and identity == ids[1] else "disabled"),
        )

    async def releases(identity):
        party = parties[ids.index(identity)]
        return [SimpleNamespace(id=str(party.release_id), sha256=party.digest, deployed_at=party.period)]

    async def run(context, action, params, connections):
        assert context is INSTALLER and isinstance(action, InspectRemovalScopeAction) and state.snapshot
        assert params.separate_releases == frozenset(external)
        epochs = dict(params.expected_epochs)
        return InspectRemovalScopeResult(
            operation_id=params.operation_id, verified=True, guarded_writes=True,
            bindings=tuple(RemovalReferenceBinding(party, None, epochs.get(party.installation_id, 0)) for party in parties),
            releases=(VerifiedRemovalRelease(
                release=request.release, wheel_digest=parties[1].digest, layout_digest="f" * 64, managed=True,
            ),),
        )

    store = Mock(spec=PluginRegistryStorage)
    store.removal_snapshot = snapshot
    store.removal_session = session
    store.verify_removal_guards = verify
    store.removal_installation = installation
    store.removal_releases = releases
    machine = AsyncMock()
    machine.run.side_effect = run
    external = {}
    runtime = PluginRuntimeStorage(tmp_path / "runtime", "postgresql://unused")
    for number, party in enumerate(reversed(parties)):
        schema = f"separate_{number}"
        runtime.write_env(schema, f"plg_{schema}", "private-password", "private-key")
        external[party.release_id] = ReferenceBackend(machine, runtime, schema, party.release_id, party.digest)
    with TemporaryDirectory(dir="/tmp") as directory:
        address = Path(directory) / "inspect.sock"
        connections = {REGISTRY: store, WHEELS_CONNECTION_KEY: Mock(spec=WheelStorage)}

        def listener(ready=True):
            return removal_listener(address, machine, connections, separate=external, worker_ready=ready)

        state.listener = listener
        state.client = RemovalInspectionController(address, timeout=1)
        state.gates = tuple(gates.values())
        state.external = external
        state.ids = ids
        state.markers = lambda: list(tmp_path.rglob(".removal-*.json"))
        yield state


async def test_separate_preview_and_missing_guards_never_hold_a_participant(separate_pair):
    pair = separate_pair
    request = pair.request
    preview = request.model_copy(update={"guard_pid": None})
    async with pair.listener(False):
        assert await pair.client.acquire(request) is None
    async with pair.listener():
        review = await pair.client.inspect(preview)
        assert review and review.worker_ready and review.epochs == tuple((key, 1) for key in pair.ids)
        assert await pair.client.acquire(preview) is None
        assert await pair.client.acquire(request.model_copy(update={"guard_pid": 74})) is None
        assert await pair.client.acquire(request.model_copy(update={"operation_id": uuid4()})) is None
        assert await pair.client.inspect(request.model_copy(update={"expected_epochs": review.epochs})) is not None
        assert not pair.calls and not pair.markers()
    pair.external.pop(request.release)
    async with pair.listener():
        assert await pair.client.acquire(request) is None
        assert not pair.calls and not pair.markers()


@pytest.mark.parametrize("lost", [False, True])
async def test_separate_refusal_and_lost_hold_reply_reopen_in_reverse_order(separate_pair, lost):
    pair = separate_pair
    pair.lost = lost
    a, b = pair.ids
    async with pair.listener():
        epochs = await pair.client.acquire(pair.request)
        if lost:
            assert epochs is None
        else:
            assert epochs == ((a, 2), (b, 2))
            guarded = pair.request.model_copy(update={"expected_epochs": epochs})
            answer = await pair.client.inspect(guarded)
            assert answer and answer.worker_ready and answer.epochs == epochs
            assert len(answer.inventories) == 2 and not hasattr(answer, "bindings")
            stale = await pair.client.inspect(guarded.model_copy(update={"expected_epochs": ((a, 1), (b, 2))}))
            assert stale and not stale.inventories and not stale.worker_ready
        pair.caller = False
        assert await pair.client.recover(pair.request)
        assert await pair.client.recover(pair.request)
    assert pair.calls == [("hold", a), ("hold", b), ("resume", b), ("resume", a)]
    assert not pair.markers() and all(gate.admission_epoch == 3 for gate in pair.gates)


async def test_interrupted_separate_admission_reopens_only_the_survivor_after_restart(separate_pair):
    import asyncio

    pair = separate_pair
    a, b = pair.ids
    async with pair.listener():
        assert await pair.client.acquire(pair.request) == ((a, 2), (b, 2))
    assert len(pair.markers()) == 2
    for marker in pair.markers():
        assert marker.stat().st_mode & 0o077 == 0
        assert "private-" not in marker.read_text()
    pair.caller = False
    pair.accepted = True
    async with pair.listener(False):
        async with asyncio.timeout(1):
            while pair.markers():
                await asyncio.sleep(0.01)
    assert pair.calls == [("hold", a), ("hold", b), ("resume", a)]
    assert pair.gates[1].maintenance_operation_id == pair.request.operation_id


async def test_recovery_refuses_a_changed_epoch_and_preserves_a_foreign_hold(separate_pair):
    pair = separate_pair
    async with pair.listener():
        assert await pair.client.acquire(pair.request)
        pair.caller = False
        unrelated = uuid4()
        pair.gates[0].maintenance_operation_id = unrelated
        pair.gates[1].admission_epoch += 1
        assert not await pair.client.recover(pair.request)
        assert pair.gates[0].maintenance_operation_id == unrelated
        assert all(gate.state.current_state == "held" for gate in pair.gates)
        assert pair.markers()
