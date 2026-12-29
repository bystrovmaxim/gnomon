"""Private progress reads cover every accepted table and stay independent of the worker."""

import asyncio
from collections import Counter
from collections.abc import Iterator
from contextlib import asynccontextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, Mock
from uuid import UUID, uuid4

import pytest
from maxitor.core.datamodel.plugins.removal_table_core_entity import RemovalTableCoreEntity
from maxitor.core.plugins.actions.read_removal_progress_action import (
    ReadRemovalProgressAction,
    ReadRemovalProgressParams,
    ReadRemovalProgressResult,
)
from maxitor.core.plugins.removal_inspection_controller import (
    PRIVATE_COMMAND,
    PROGRESS_LIMIT,
    PROGRESS_RESPONSE,
    RemovalInspectionController,
)
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from maxitor.core.plugins.storage.wheel_storage import WHEELS_CONNECTION_KEY, WheelStorage
from maxitor.plugin_installer.loop import INSTALLER
from maxitor.plugin_installer.removal_inspection import removal_listener

pytest_plugins = ("tests.test_plugin_removal_batches",)


@pytest.fixture
def address() -> Iterator[Path]:
    with TemporaryDirectory(dir="/tmp") as directory:
        yield Path(directory) / "progress.sock"


async def test_progress_revalidates_all_versions_in_one_read_only_snapshot(address, accepted):
    case = accepted
    org = case.target.organization
    installation = case.target.installation
    client = RemovalInspectionController(address)
    active = False

    @asynccontextmanager
    async def snapshot():
        nonlocal active
        assert not active
        active = True
        try:
            yield
        finally:
            active = False

    async def count(organization, tables):
        assert active and organization == org
        assert {(t.namespace, t.id) for t in tables} == {
            (schema, name) for schema in ("sample_1_0_0", "sample_2_0_0") for name in ("items", "items_versions")
        }
        return sum(case.counts.get((t.namespace, t.id), 0) for t in tables)

    case.registry.removal_snapshot = snapshot
    case.registry.count_removal_rows = AsyncMock(side_effect=count)
    async with removal_listener(address, case.machine, {**case.connections, REGISTRY: case.registry}):
        observed = (await client.progress(org, (installation,)))[installation]
        assert observed.available and observed.remaining_records == 2508 and not observed.resumed
        assert "sample_" not in observed.model_dump_json()
        case.interval(case.target.release, "removing", "RemovalPickup")
        case.counts["sample_1_0_0", "items_versions"] -= 1000
        ongoing = (await client.progress(org, (installation,)))[installation]
        assert ongoing.available and ongoing.remaining_records == 1508 and not ongoing.resumed
        case.interval(case.target.release, "removing", "RemovalTakeover")
        case.counts.clear()
        empty = (await client.progress(org, (installation,)))[installation]
        assert empty.available and empty.remaining_records == 0 and empty.resumed
        assert case.history[-1].state.current_state == "removing"
    assert not active and case.registry.count_removal_rows.await_count == 3
    case.registry.lock_removal.assert_not_called()
    case.registry.delete_removal_rows.assert_not_called()


async def test_unknown_progress_never_becomes_zero_or_uses_another_installation(accepted):
    case = accepted
    case.registry.count_removal_rows = AsyncMock()
    params = ReadRemovalProgressParams(organization=case.target.organization, installation=case.target.installation)
    for stale in (
        params.model_copy(update={"organization": uuid4()}), params.model_copy(update={"installation": uuid4()}),
    ):
        result = await case.machine.run(INSTALLER, ReadRemovalProgressAction(), stale, case.connections)
        assert not result.available and result.remaining_records is None
    scopes = case.registry.removal_scopes.return_value
    missing = scopes.pop()
    result = await case.machine.run(INSTALLER, ReadRemovalProgressAction(), params, case.connections)
    assert not result.available and result.remaining_records is None
    case.registry.count_removal_rows.assert_not_called()
    scopes.append(missing)
    for invalid in (None, -1, False):
        case.registry.count_removal_rows.return_value = invalid
        result = await case.machine.run(INSTALLER, ReadRemovalProgressAction(), params, case.connections)
        assert not result.available and result.remaining_records is None
    case.interval(case.target.release, "removed", "CompletePluginRemovalAction")
    result = await case.machine.run(INSTALLER, ReadRemovalProgressAction(), params, case.connections)
    assert not result.available and result.remaining_records is None
    assert case.registry.count_removal_rows.await_count == 3


async def test_count_is_scoped_in_each_schema_and_never_returns_a_partial_sum(monkeypatch):
    org = uuid4()
    tables = tuple(RemovalTableCoreEntity.partial(id="items", namespace=f"sample_{i}_0_0") for i in (1, 2))
    registry = PluginRegistryStorage(connection_params="postgresql://unused")
    values = AsyncMock(side_effect=(11, 13, 11, None))
    monkeypatch.setattr(registry, "_fetchval", values)
    assert await registry.count_removal_rows(org, ()) == 0
    assert await registry.count_removal_rows(org, tables) == 24
    for table, call in zip(tables, values.await_args_list, strict=True):
        sql, arguments = call.args
        assert f'"{table.namespace}"."items"' in sql
        assert "WHERE organization_id=$1" in sql and arguments == (org,)
    with pytest.raises(ValueError):
        await registry.count_removal_rows(org, tables)


async def test_overlapping_private_lists_share_only_an_inflight_read_for_the_same_organization(address):
    client = RemovalInspectionController(address)
    org, other, slow, independent, failed = (uuid4() for _ in range(5))
    entered, finish = asyncio.Event(), asyncio.Event()
    calls: Counter[tuple[UUID, UUID]] = Counter()

    async def run(context, action, params, bindings):
        assert context is INSTALLER and isinstance(action, ReadRemovalProgressAction)
        key = (params.organization, params.installation)
        calls[key] += 1
        if key == (org, slow):
            entered.set()
            await finish.wait()
        if params.installation == failed:
            finish.set()
            raise ValueError("incomplete count after an earlier table")
        return ReadRemovalProgressResult(
            organization=params.organization, installation=params.installation, available=True,
            remaining_records=11 if params.organization == org else 13,
        )

    machine, registry = AsyncMock(), Mock(spec=PluginRegistryStorage)
    machine.run.side_effect = run
    registry.removal_snapshot = Mock(side_effect=AsyncMock)
    connections = {REGISTRY: registry, WHEELS_CONNECTION_KEY: Mock(spec=WheelStorage)}
    async with removal_listener(address, machine, connections):
        first = asyncio.create_task(client.progress(org, (slow, independent)))
        await asyncio.wait_for(entered.wait(), 1)
        foreign = await client.progress(other, (slow,))
        assert foreign[slow].remaining_records == 13
        second = await client.progress(org, (slow, failed))
        assert not second[failed].available and second[failed].remaining_records is None
        assert second[slow].remaining_records == 11
        earlier = await first
        assert earlier[slow] == second[slow] and earlier[independent].remaining_records == 11
        assert calls == {(org, slow): 1, (other, slow): 1, (org, independent): 1, (org, failed): 1}
        assert (await client.progress(org, (slow,)))[slow].remaining_records == 11
        assert calls[org, slow] == 2


async def test_stalled_count_expires_without_discarding_an_independent_result(address):
    org, stalled, good = (uuid4() for _ in range(3))
    cancelled = asyncio.Event()

    async def run(context, action, params, bindings):
        if params.installation == stalled:
            try:
                await asyncio.Event().wait()
            finally:
                cancelled.set()
        return ReadRemovalProgressResult(
            organization=org, installation=params.installation, available=True, remaining_records=1,
        )

    machine, registry = AsyncMock(), Mock(spec=PluginRegistryStorage)
    machine.run.side_effect = run
    registry.removal_snapshot = Mock(side_effect=AsyncMock)
    connections = {REGISTRY: registry, WHEELS_CONNECTION_KEY: Mock(spec=WheelStorage)}
    async with removal_listener(address, machine, connections):
        results = await asyncio.wait_for(RemovalInspectionController(address).progress(org, (stalled, good)), 6)
        assert cancelled.is_set()
        assert not results[stalled].available and results[stalled].remaining_records is None
        assert results[good].remaining_records == 1


async def test_private_progress_rejects_stale_duplicate_foreign_and_unrequested_observations(monkeypatch):
    client = RemovalInspectionController(None)
    org, good, missing, duplicate, foreign, extra = (uuid4() for _ in range(6))
    keys = (good, missing, duplicate, foreign)
    stale = False
    calls = []

    async def exchange(data):
        request = PRIVATE_COMMAND.validate_json(data, strict=True)
        assert request[0] == "progress"
        _, operation, organization, identities = request
        assert (organization, identities) == (org, keys)
        calls.append(operation)
        rows = tuple(ReadRemovalProgressResult(
            organization=org if key != foreign else uuid4(), installation=key, available=True, remaining_records=7,
        ) for key in (good, duplicate, duplicate, foreign, extra))
        return PROGRESS_RESPONSE.dump_json(("progress", uuid4() if stale else operation, rows))

    monkeypatch.setattr(client, "_exchange", exchange)
    results = await client.progress(org, keys)
    assert set(results) == set(keys) and results[good].remaining_records == 7
    assert all(not results[key].available and results[key].remaining_records is None for key in keys[1:])
    stale = True
    assert all(not row.available for row in (await client.progress(org, keys)).values())
    assert await client.progress(org, ()) == {}
    oversized = tuple(uuid4() for _ in range(PROGRESS_LIMIT + 1))
    assert all(not row.available for row in (await client.progress(org, oversized)).values())
    assert len(set(calls)) == 2
