"""Only deployments owned by the exact installation can contribute to its verified removal scope."""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from maxitor.core.datamodel.plugins.removal_table_core_entity import RemovalTableCoreEntity
from maxitor.core.plugins.actions.inspect_removal_scope_action import InspectRemovalScopeResult
from maxitor.core.plugins.entities import PluginCoreEntity, PluginVersionCoreEntity, PluginVersionLifecycle
from maxitor.core.plugins.wheel import WheelContents
from maxitor.plugin_installer.loop import INSTALLER
from maxitor_plugin_sdk.events.machine import EventMachine

from aoa.action_machine.domain import AssociationOne

from .removal_test_tables import physical

RELEASE = uuid4()


def reviewed_deployments(
    parent: PluginCoreEntity, start: datetime, versions: list[UUID], fault: str | None,
) -> tuple[list[PluginVersionCoreEntity], dict[str, WheelContents]]:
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
    return deployments, wheels


async def inspect_release_history(fault: str | None = None) -> InspectRemovalScopeResult:
    from unittest.mock import AsyncMock, Mock

    from maxitor.core.plugins.actions.inspect_removal_scope_action import (
        InspectRemovalScopeAction,
        InspectRemovalScopeParams,
    )
    from maxitor.core.plugins.entities import (
        OrganizationPluginCoreEntity,
        OrganizationPluginLifecycle,
    )
    from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY
    from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import PluginRegistryStorageWrapper
    from maxitor.core.plugins.storage.wheel_storage import WHEELS_CONNECTION_KEY, WheelStorage

    org, installed, plugin, next_release = (uuid4() for _ in range(4))
    parent = PluginCoreEntity.partial(id=str(plugin), name="sample", passport_id="org.sample")
    start = datetime(2026, 1, 1, tzinfo=UTC)
    versions = [RELEASE, next_release]
    if fault == "staging":
        versions.append(uuid4())
    deployments, wheels = reviewed_deployments(parent, start, versions, fault)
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
