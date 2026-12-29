"""Private removal evidence must be complete before any destructive operation becomes eligible."""

from collections.abc import Iterable
from dataclasses import replace
from typing import Any, Literal
from uuid import uuid4

import pytest
from maxitor.core.datamodel.plugins.removal_table_core_entity import RemovalTableCoreEntity
from maxitor.core.plugins.actions.inspect_removal_scope_action import InspectRemovalScopeResult
from maxitor.core.plugins.actions.plan_removal_batches_action import (
    PlanRemovalBatchesAction,
    PlanRemovalBatchesParams,
    PlanRemovalBatchesResult,
)
from maxitor.plugin_installer.loop import INSTALLER
from maxitor_plugin_sdk.events.machine import EventMachine
from maxitor_plugin_sdk.plugin_schema import Column, Key, PluginSchema, Table

ITEMS = Table("items", "Items", (Column("name", "text", False, "Item name"),), ("id",))
USES = Table(
    "uses", "Uses", (Column("item_id", "uuid", False, "Item"),), ("id",),
    keys=(Key(("item_id",), "items", ("id",)),), mechanics=True,
)
RELEASE = uuid4()


def physical(
    name: str, *, parents: tuple[str, ...] = (), namespace: str = "sample_1_0_0",
) -> RemovalTableCoreEntity:
    history = name.endswith("_versions")
    own = "item_id" if name == "uses" else "name"
    service = ("valid_from_at", "valid_to_at", "valid_during", "author_id", "operation", "closed_by", "closed_operation")
    return RemovalTableCoreEntity(
        id=name, namespace=namespace, columns=(("organization_id", "id", *service) if history else ("id", "organization_id"))
        + (own, "created_at", "updated_at"),
        kinds=(("uuid", "uuid", "timestamptz", "timestamptz", "tstzrange", "uuid", "text", "uuid", "text")
               if history else ("uuid", "uuid")) + ("uuid" if name == "uses" else "text", "timestamptz", "timestamptz"),
        update_columns=(),
        primary_key=("organization_id", "id", "valid_from_at") if history else ("organization_id", "id"),
        foreign_keys=tuple(
            f"organization_id,{'item_id' if name == 'uses' else 'id'}->{parent}:organization_id,id" for parent in parents
        ),
        parents=parents, indexed=True, owned=True, restricted=True, rights=("DELETE", "INSERT", "SELECT", "UPDATE"),
        definition=("fixture",), foreign_access=True,
    )


async def plan(
    tables: Iterable[RemovalTableCoreEntity], contract: PluginSchema = PluginSchema(tables=(ITEMS, USES)),
) -> PlanRemovalBatchesResult:
    return await EventMachine().machine.run(
        INSTALLER, PlanRemovalBatchesAction(),
        PlanRemovalBatchesParams(release=RELEASE, namespace="sample_1_0_0", login="plg_sample_1_0_0",
                                 declaration=contract, layout=tuple(tables)), {},
    )


async def test_history_and_children_come_first_and_inventory_order_is_stable():
    tables = [physical("items"), physical("items_versions"), physical("uses", parents=("items",))]
    result = await plan(tables)
    assert result.valid
    assert result.tables == ("uses", "items_versions", "items")
    assert result == await plan(reversed(tables))
    changed = tables[0].model_copy(update={"definition": ("changed",)})
    assert (await plan([changed, *tables[1:]])).digest != result.digest


@pytest.mark.parametrize("fault", ["absent", "extra", "index", "foreign", "owner", "rights", "key", "columns", "incoming", "cycle", "type"])
async def test_incomplete_or_unsafe_physical_evidence_refuses_every_table(fault):
    tables = [physical("items"), physical("items_versions"), physical("uses", parents=("items",))]
    contract = PluginSchema(tables=(ITEMS, USES))
    if fault == "absent":
        tables.pop(1)
    elif fault == "extra":
        tables.append(physical("staging"))
    elif fault == "cycle":
        contract = PluginSchema(tables=(replace(ITEMS, keys=(Key(("id",), "uses", ("id",)),)), USES))
        tables[0] = physical("items", parents=("uses",))
    else:
        changes: dict[str, dict[str, Any]] = {
            "type": {"kinds": ("text", *tables[0].kinds[1:])},
            "index": {"indexed": False}, "foreign": {"foreign_access": False},
            "owner": {"owned": False}, "rights": {"rights": ("SELECT",)},
            "key": {"primary_key": ("id",)}, "columns": {"columns": ("id",)},
            "incoming": {"restricted": False},
        }
        tables[0] = tables[0].model_copy(update=changes[fault])
    result = await plan(tables, contract)
    assert not result.valid and not result.tables and not result.digest


@pytest.mark.parametrize("fault", ["type", "parent", "dictionary_key"])
async def test_sdk_inventory_must_match_the_reviewed_types_and_keys(fault):
    from maxitor_plugin_sdk.plugin_schema import reference_inventory, reference_permissions

    roles = ("owner", "consumer")
    contract = PluginSchema(tables=(ITEMS,), reference_roles=roles)
    permissions = {key: (insert, grants) for key, insert, grants in reference_permissions(roles)}
    tables = [physical("items"), physical("items_versions")]
    for item in reference_inventory(roles):
        insert, grants = permissions[item.name]
        tables.append(RemovalTableCoreEntity(
            id=item.name, namespace="sample_1_0_0", columns=item.columns, kinds=item.kinds,
            update_columns=tuple(sorted(grants)), foreign_keys=item.foreign_keys,
            primary_key=item.primary_key, parents=item.parents, indexed=True, owned=True, restricted=True,
            rights=("INSERT", "SELECT") if insert else ("SELECT",), definition=("fixture",), foreign_access=True,
        ))
    original = await plan(tables, contract)
    assert original.valid and original.tables[-1] == "reference_admissions"
    assert "reference_admission_states" not in original.tables
    target = "reference_admission_states" if fault == "dictionary_key" else "reference_admissions"
    for index, row in enumerate(tables):
        if row.id == target:
            changes: dict[str, dict[str, Any]] = {
                "type": {"kinds": ("text", *row.kinds[1:])},
                "parent": {"parents": ()},
                "dictionary_key": {"primary_key": ("created_at",)},
            }
            tables[index] = row.model_copy(update=changes[fault])
    result = await plan(tables, contract)
    assert not result.valid and not result.tables and not result.digest


async def inspect_release_history(fault: str | None = None) -> InspectRemovalScopeResult:
    from datetime import UTC, datetime, timedelta
    from unittest.mock import AsyncMock, Mock

    from maxitor.core.plugins.actions.inspect_removal_scope_action import (
        InspectRemovalScopeAction,
        InspectRemovalScopeParams,
    )
    from maxitor.core.plugins.entities import (
        OrganizationPluginCoreEntity,
        OrganizationPluginLifecycle,
        PluginCoreEntity,
        PluginVersionCoreEntity,
        PluginVersionLifecycle,
    )
    from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY
    from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import PluginRegistryStorageWrapper
    from maxitor.core.plugins.storage.wheel_storage import WHEELS_CONNECTION_KEY, WheelStorage
    from maxitor.core.plugins.wheel import WheelContents

    from aoa.action_machine.domain import AssociationOne

    org, installed, plugin, next_release = (uuid4() for _ in range(4))
    parent = PluginCoreEntity.partial(id=str(plugin), name="sample", passport_id="org.sample")
    start = datetime(2026, 1, 1, tzinfo=UTC)
    versions = [RELEASE, next_release]
    if fault == "staging":
        versions.append(uuid4())
    deployments, wheels = [], {}
    for number, release in enumerate(versions, 1):
        digest = str(number) * 64
        version = f"{number}.0.0"
        namespace = f"sample_{number}_0_0"
        managed = fault != "external"
        deployments.append(PluginVersionCoreEntity.partial(
            id=str(release), plugin=AssociationOne(id=parent.id, entity=parent), version=version, sha256=digest,
            deployed_at=start + timedelta(days=1) if fault == "late" else start, state=PluginVersionLifecycle("withdrawn" if number == 2 else "active"),
            schema_name=namespace if managed else None, database_user="plg_" + namespace if managed else None,
        ))
        passport: dict[str, Any] = {"id": "org.sample", "name": "sample", "version": version}
        if managed:
            passport["database"] = {"schema": "schema.yaml"}
        wheels[digest] = WheelContents("sample", version, passport, {"schema.yaml": """schema: 1
tables:
  items:
    description: Items.
    columns:
      name: {type: text, nullable: false, description: Item name.}
"""}, guarded_writes=not (fault == "legacy" and number == 2))
    rows = []
    for pos, (version_id, status, operation) in enumerate((
        (RELEASE, "installing", "RequestInstallAction"),
        (RELEASE, "enabled", "DeployAndInstallAction"),
        (next_release, "enabled", "ControlledHandoverAction"),
        (RELEASE, "enabled", "ControlledHandoverAction"),
        (RELEASE, "disabled", "DisablePluginAction"),
    )):
        rows.append(OrganizationPluginCoreEntity.partial(
            id=str(installed), organization_id=str(org), plugin_id=str(plugin), plugin_version_id=str(version_id),
            state=OrganizationPluginLifecycle(status), valid_from_at=start + timedelta(hours=pos),
            valid_to_at=start + timedelta(hours=pos + 1) if pos < 4 else None, operation=operation,
            created_at=start, updated_at=start + timedelta(hours=pos) if pos else None,
        ))
    if fault == "switch":
        rows[2] = rows[2].model_copy(update={"operation": "not_a_handover"})
    if fault == "origin":
        rows[0] = rows[0].model_copy(update={"operation": "not_an_install"})
    store = Mock(spec=PluginRegistryStorageWrapper)
    store.removal_installation = AsyncMock(return_value=rows[-1])
    store.installation_intervals = AsyncMock(return_value=rows if fault != "gap" else rows[:2] + rows[3:])
    store.removal_releases = AsyncMock(return_value=deployments[:1] if fault == "missing" else deployments)
    store.preceding_installations = AsyncMock(return_value=[])
    if fault == "prior":
        earlier = OrganizationPluginCoreEntity.partial(
            id=str(uuid4()), state=OrganizationPluginLifecycle("removed"),
            created_at=start - timedelta(days=10), updated_at=start - timedelta(days=1),
        )
        store.preceding_installations.return_value = [earlier]
    layouts = {
        release: tuple(physical(name, namespace=f"sample_{number}_0_0") for name in ("items_versions", "items"))
        for number, release in enumerate(versions, 1)
    }
    store.removal_layout = AsyncMock(side_effect=layouts.__getitem__)
    store.populated_tables = AsyncMock(return_value=[RemovalTableCoreEntity.partial(id="items")])
    wheel_store = Mock(spec=WheelStorage)
    wheel_store.contents.side_effect = wheels.__getitem__
    result = await EventMachine().machine.run(
        INSTALLER, InspectRemovalScopeAction(),
        InspectRemovalScopeParams(organization=org, installation=installed, operation_id=uuid4(),
                                  release=next_release if fault == "changed" else RELEASE),
        {REGISTRY: store, WHEELS_CONNECTION_KEY: wheel_store},
    )
    if fault == "external":
        store.removal_layout.assert_not_called()
        store.populated_tables.assert_not_called()
    store.insert_removal_scope.assert_not_called()
    return result


@pytest.mark.parametrize("fault", [None, "external"])
async def test_disabled_installation_includes_a_withdrawn_release_once_after_rollback(fault):
    result = await inspect_release_history(fault)
    assert result.verified and len(result.releases) == 2
    assert {item.wheel_digest for item in result.releases} == {"1" * 64, "2" * 64}
    assert all(item.managed == (fault is None) for item in result.releases)


@pytest.mark.parametrize("fault", ["gap", "missing", "staging", "changed", "prior", "origin", "switch", "late"])
async def test_inspection_never_accepts_a_partial_scope(fault):
    result = await inspect_release_history(fault)
    assert not result.verified and not result.releases


def test_write_guard_declaration_is_bound_to_the_reviewed_plugin():
    from hashlib import sha256
    from io import BytesIO
    from zipfile import ZipFile

    from maxitor.core.plugins.wheel import WheelRefusedError, read_wheel

    plugin = "[maxitor.plugins]\nsample = sample_plugin\n"
    guard = "[maxitor.installation_writes]\nsample = maxitor_plugin_sdk.check_installation_write_action:CheckInstallationWriteAction\n"
    for entries, supported in (
        (plugin + guard, True), (plugin, False), (guard, False), ("", False),
        (plugin + guard.replace("sample =", "other ="), False),
        (plugin + guard.replace("sample =", "Sample ="), False),
        (plugin + guard.replace("CheckInstallationWriteAction", "Other"), False),
        (plugin + guard + guard, False), (plugin.replace("sample_plugin", "other_plugin") + guard, False),
    ):
        stream = BytesIO()
        with ZipFile(stream, "w") as archive:
            archive.writestr("sample-1.0.0.dist-info/METADATA", "Name: sample\nVersion: 1.0.0\n")
            archive.writestr("sample_plugin/maxitor-plugin.yaml", "name: sample\nversion: 1.0.0\n")
            if entries:
                archive.writestr("sample-1.0.0.dist-info/entry_points.txt", entries)
        raw = stream.getvalue()
        wheel = read_wheel(raw, expected_sha256=sha256(raw).hexdigest())
        assert wheel.guarded_writes is supported, entries
        with pytest.raises(WheelRefusedError):
            read_wheel(raw, expected_sha256="a" * 64)


async def test_worker_opt_in_cannot_clear_a_legacy_writer_on_an_earlier_release():
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from unittest.mock import AsyncMock, Mock

    from maxitor.core.plugins.actions.inspect_removal_scope_action import InspectRemovalScopeParams
    from maxitor.core.plugins.removal_inspection_controller import RemovalInspectionController
    from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
    from maxitor.core.plugins.storage.wheel_storage import WHEELS_CONNECTION_KEY, WheelStorage
    from maxitor.plugin_installer.removal_inspection import removal_listener

    supported = await inspect_release_history()
    legacy = await inspect_release_history("legacy")
    assert supported.guarded_writes and not legacy.guarded_writes
    machine = AsyncMock()
    store = Mock(spec=PluginRegistryStorage)
    store.removal_snapshot = Mock(return_value=AsyncMock())
    connections = {REGISTRY: store, WHEELS_CONNECTION_KEY: Mock(spec=WheelStorage)}
    with TemporaryDirectory(dir="/tmp") as directory:
        address = Path(directory) / "inspect.sock"
        client = RemovalInspectionController(address, timeout=1)
        for result, ready, eligible in ((supported, False, False), (legacy, True, False), (supported, True, True)):
            machine.run.return_value = result
            request = InspectRemovalScopeParams(
                operation_id=result.operation_id, organization=uuid4(), installation=uuid4(), release=RELEASE,
            )
            async with removal_listener(address, machine, connections, worker_ready=ready):
                answer = await client.inspect(request)
                assert answer and answer.verified and len(answer.releases) == 2
                assert answer.worker_ready is eligible


async def test_private_socket_only_accepts_bounded_read_contract(monkeypatch):
    import asyncio
    import json
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from unittest.mock import AsyncMock, Mock

    from maxitor.core.plugins.actions.inspect_removal_scope_action import (
        InspectRemovalScopeParams,
        InspectRemovalScopeResult,
    )
    from maxitor.core.plugins.removal_inspection_controller import RemovalInspectionController
    from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
    from maxitor.core.plugins.storage.wheel_storage import WHEELS_CONNECTION_KEY, WheelStorage
    from maxitor.core.settings import CoreSettings
    from maxitor.plugin_installer.removal_inspection import removal_listener
    from maxitor.plugin_installer.settings import InstallerSettings

    request = InspectRemovalScopeParams(
        operation_id=uuid4(), organization=uuid4(), installation=uuid4(), release=RELEASE,
    )
    machine = AsyncMock()
    machine.run.return_value = InspectRemovalScopeResult(operation_id=request.operation_id, verified=False)
    store = Mock(spec=PluginRegistryStorage)
    store.removal_snapshot = Mock(return_value=AsyncMock())
    connections = {REGISTRY: store, WHEELS_CONNECTION_KEY: Mock(spec=WheelStorage)}
    with TemporaryDirectory(dir="/tmp") as directory:
        address = Path(directory) / "inspect.sock"
        monkeypatch.setenv("MAXITOR_REMOVAL_SOCKET", str(address))
        monkeypatch.setenv("MAXITOR_SESSION_SECRET", "test")
        monkeypatch.setenv("MAXITOR_GATEWAY_KEY_FILE", str(Path(directory) / "unused"))
        monkeypatch.setenv("MAXITOR_INSTALLER_DSN", "postgresql://unused")
        assert InstallerSettings.from_environment(preparing=True).removal_socket == address
        assert CoreSettings.from_environment().removal_socket == address
        client = RemovalInspectionController(address, timeout=1.0)
        assert await client.inspect(request) is None
        async with removal_listener(address, machine, connections):
            assert address.stat().st_mode & 0o077 == 0
            with pytest.raises(OSError):
                async with removal_listener(address, machine, connections):
                    pytest.fail("another listener replaced the owner")
            result = await client.inspect(request)
            assert result is not None
            assert result.model_dump() == machine.run.return_value.model_dump()
            assert machine.run.await_args.args[0] == INSTALLER
            assert machine.run.await_args.args[2] == request
            assert machine.run.await_count == 1
            invalid = json.dumps({**request.model_dump(mode="json"), "delete": True})
            for payload in (b"{}", invalid.encode(), b"x" * 8192):
                reader, writer = await asyncio.open_unix_connection(str(address))
                writer.write(payload + b"\n")
                await writer.drain()
                assert await asyncio.wait_for(reader.readline(), timeout=1) in (b"", b"null\n")
                writer.close()
                await writer.wait_closed()
            assert machine.run.await_count == 1
            machine.run.return_value = InspectRemovalScopeResult(operation_id=uuid4(), verified=False)
            assert await client.inspect(request) is None
            monkeypatch.setattr(RemovalInspectionController, "trusted_peer", staticmethod(lambda stream: False))
            assert await client.inspect(request) is None
            assert machine.run.await_count == 2
        assert not address.exists()
        Path(directory).chmod(0o755)
        with pytest.raises(PermissionError):
            async with removal_listener(address, machine, connections):
                pytest.fail("an unprotected directory was accepted")


async def test_an_unresponsive_listener_cannot_hold_up_a_review():
    import asyncio
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from maxitor.core.plugins.actions.inspect_removal_scope_action import InspectRemovalScopeParams
    from maxitor.core.plugins.removal_inspection_controller import RemovalInspectionController

    async def stalled(reader, writer):
        await reader.read()
        writer.close()
        await writer.wait_closed()

    with TemporaryDirectory(dir="/tmp") as directory:
        address = Path(directory) / "stall.sock"
        async with await asyncio.start_unix_server(stalled, str(address)):
            address.chmod(0o600)
            client = RemovalInspectionController(address, timeout=0.1)
            request = InspectRemovalScopeParams(
                operation_id=uuid4(), organization=uuid4(), installation=uuid4(), release=RELEASE,
            )
            assert await asyncio.wait_for(client.inspect(request), timeout=1) is None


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
