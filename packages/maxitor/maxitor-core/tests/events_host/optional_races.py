"""A real intake and a real release handover wait on each other in both orders."""

import asyncio
from datetime import timedelta
from unittest.mock import patch
from uuid import UUID

import httpx
import pytest
from events_host import ORG
from fixtures_events import TEN
from maxitor.core.plugins.storage.plugin_registry_storage import PluginRegistryStorage
from maxitor.core.plugins.storage.plugins_storage import PluginsStorage

from .controls import Clock


async def allocation(case, record):
    return await case.conn.fetch(
        """SELECT d.id, d.event_queue_id, d.position, d.optional_period_id, d.written_at,
                  d.resolution_code, q.next_position, h.acknowledged_mark
             FROM event_deliveries d JOIN event_queues q ON q.id=d.event_queue_id
             JOIN event_queue_heads h ON h.event_queue_id=q.id
            WHERE q.organization_id=$1 AND q.subscriber_key=$2 AND d.event_acceptance_id=$3""",
        ORG,
        case.subscriber,
        UUID(record["id"]),
    )


async def compete(case, *, intake_first):
    """Park intake just before or after acquiring the shared lock. Observe the actual PostgreSQL waiter."""
    shared, select_guard = PluginsStorage.lifecycle_guard, PluginRegistryStorage.lifecycle_guard
    arrived, starting, release = asyncio.Event(), asyncio.Event(), asyncio.Event()
    pids = {}

    async def intake(store, organization, *, exclusive):
        if exclusive or str(organization) != ORG:
            return await shared(store, organization, exclusive=exclusive)
        pids["intake"] = store._require_connection().get_server_pid()
        if intake_first:
            await shared(store, organization, exclusive=False)
        arrived.set()
        await (release if intake_first else starting).wait()
        if not intake_first:
            await shared(store, organization, exclusive=False)

    async def selection(store, organization, *, exclusive):
        if not exclusive or str(organization) != ORG:
            return await select_guard(store, organization, exclusive=exclusive)
        pids["selection"] = store._require_connection().get_server_pid()
        if not intake_first:
            await select_guard(store, organization, exclusive=True)
        starting.set()
        if intake_first:
            await select_guard(store, organization, exclusive=True)
        else:
            await release.wait()

    with (
        patch.object(PluginsStorage, "lifecycle_guard", intake),
        patch.object(PluginRegistryStorage, "lifecycle_guard", selection),
    ):
        async with asyncio.timeout(20), asyncio.TaskGroup() as tasks:
            publishing = tasks.create_task(case.submit("notes", written_at=TEN))
            await arrived.wait()
            switching = tasks.create_task(case.switch("withdrawn"))
            await starting.wait()
            owner, waiter = ("intake", "selection") if intake_first else ("selection", "intake")
            while not await case.conn.fetchval("SELECT $1::int = ANY(pg_blocking_pids($2))", pids[owner], pids[waiter]):
                assert not publishing.done() and not switching.done()
                await asyncio.sleep(0.01)
            release.set()

    (record,) = publishing.result()
    result = switching.result()
    assert result.switched is not intake_first
    assert sum(result.blocked.values()) == int(intake_first)
    assert await case.conn.fetchval("SELECT count(*) FROM event_acceptances WHERE id=$1", record["id"]) == 1
    assert len(await allocation(case, record)) == int(intake_first)
    return record


async def rollback(case, period):
    """Interrupt a real handover after the period update, before the surrounding transaction commits."""
    close = PluginRegistryStorage.end_event_periods

    async def interrupt(store, organization, ids, at):
        await close(store, organization, ids, at)
        assert period in ids
        raise RuntimeError("injected interrupted selection")

    with (
        patch.object(PluginRegistryStorage, "end_event_periods", interrupt),
        pytest.raises(RuntimeError, match="injected interrupted selection"),
    ):
        await case.switch("withdrawn")
    row = await case.conn.fetchrow(
        """SELECT op.plugin_version_id, ep.started_at, ep.ended_at
             FROM plugin_event_periods ep JOIN organization_plugin op
               ON op.id=ep.subscriber_organization_plugin_id AND op.organization_id=ep.organization_id
            WHERE ep.id=$1""",
        period,
    )
    assert str(row["plugin_version_id"]) == str(case.release)
    assert row["started_at"] == TEN and row["ended_at"] is None


async def check(root, state, prepare):
    async with prepare(root, state, "selection-first", variant="standalone") as case:
        before = await compete(case, intake_first=False)
        assert (await case.switch("repair")).switched
        await case.restart(reconcile=True)
        await case.send([before])
        assert not await allocation(case, before)
        assert await case.count() == 0

    async with prepare(root, state, "intake-first", variant="standalone") as case:
        record = await compete(case, intake_first=True)
        (original,) = await allocation(case, record)
        assert original["position"] == 1 and original["written_at"] == TEN
        period = original["optional_period_id"]
        assert period and original["next_position"] == 2
        clock = Clock()

        async def lost(request):
            response = await case.receive(request)
            assert response.status_code == 200 and response.json() == {"id": record["id"], "received": True}
            raise httpx.ReadError("lost committed receipt")

        assert (await case.worker(lost).step(clock.now)).status == "retry"
        assert await case.count() == 1 and await case.mark() == 1
        assert (await case.switch("repair")).switched
        await case.restart(reconcile=True)
        await case.send([record])
        assert await allocation(case, record) == [original]
        retry = case.worker()
        assert (await retry.step(clock.now + timedelta(minutes=5))).status == "delivered"
        assert (await retry.step(clock.now + timedelta(minutes=10))).status == "idle"
        assert await case.count() == 1 and await case.mark() == 1
        (settled,) = await allocation(case, record)
        assert settled["id"] == original["id"] and settled["resolution_code"] == "delivered"
        assert settled["acknowledged_mark"] == settled["next_position"] == 2
        await rollback(case, period)
        await case.restart(reconcile=True)
        await case.send([record])
        assert await allocation(case, record) == [settled]
        assert await case.count() == 1

    return {
        "selection_first": {"id": before["id"], "copies": 0},
        "intake_first": {"id": record["id"], "copies": 1, "committed": 1, "attempts": 2},
        "verified_blocking_orders": 2,
        "rollback_preserved_start": TEN.isoformat(),
        "new_positions_on_replay": 0,
    }
