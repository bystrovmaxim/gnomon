"""Quarantine inactive backups and rotate authority before inspecting a restored installation."""

from typing import Any, Literal, cast
from uuid import UUID, uuid4

from maxitor.core.plugins.actions.resolve_plugin_connections_action import Selection
from maxitor.core.plugins.installer_role import InstallerRole
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.reference_restore import ReferenceRestore
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from maxitor_plugin_sdk.references.reference_domain_inventory import ReferenceDomainInventoryParams
from maxitor_plugin_sdk.references.reference_participant import ReferenceParticipant
from pydantic import Field

from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class PrepareReferenceRestoreParams(BaseParams):
    restore: ReferenceRestore | None = Field(default=None, description="Restore only under an explicit private request")


class PrepareReferenceRestoreResult(BaseResult):
    scopes: tuple[tuple[str, ReferenceDomainInventoryParams], ...] = Field(default=(), description="Reviewed schemas and their held epochs")


@meta(description="Fence stale reference copies and hold the exact participants of a restore", domain=PluginsDomain)
@check_roles(InstallerRole)
@connection(PluginRegistryStorage, key=REGISTRY, description="Deployment selection and admission gates only")
class PrepareReferenceRestoreAction(BaseAction[PrepareReferenceRestoreParams, PrepareReferenceRestoreResult]):
    @regular_aspect("Close restored open copies of inactive releases without touching active organizations")
    async def copies_aspect(
        self, params: PrepareReferenceRestoreParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        store = cast(PluginRegistryStorage, connections[REGISTRY])
        for release in await store.reference_versions():
            if not release.schema_name:
                raise ValueError("unverified reference schema")
            for gate in await store.reference_gates(release.schema_name):
                if gate.state.current_state != "open":
                    continue
                key = str(gate.organization_id)
                async with store.transaction():
                    await store.deployment_guard(organization=key)
                    selected = await store.selections(key)
                    if any(
                        row.id == str(gate.organization_plugin_id) and row.plugin_version_id == release.id
                        and row.plugin_id == release.plugin.id and row.state.current_state in ("enabled", "disabled")
                        and row.is_field_loaded("created_at") for row in selected
                    ):
                        continue
                    await store.lock_reference_gate(gate.organization_id, gate.organization_plugin_id)
                    await store.close_reference_gate(release.schema_name, gate, uuid4())
        return {}

    @summary_aspect("Rotate the old activation and drain every direct peer under the same maintenance identity")
    async def hold_summary(
        self, params: PrepareReferenceRestoreParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> PrepareReferenceRestoreResult:
        restore = params.restore
        if restore is None:
            return PrepareReferenceRestoreResult()
        store = cast(PluginRegistryStorage, connections[REGISTRY])
        key = str(restore.organization)
        async with store.transaction():
            await store.deployment_guard(organization=key)
            rows = [s for s in await store.selections(key) if s.state.current_state in ("enabled", "disabled")]
            releases = {v.id: v for v in await store.releases([s.plugin_version_id for s in rows])}
            selected = {s.id: Selection.from_release(releases[s.plugin_version_id], key, False) for s in rows}
            local = selected.get(str(restore.installation))
            if not local or not local.references.version:
                raise ValueError("missing reference selection")
            owners = {use.owner for use in local.references.uses}
            affected = sorted((
                s for s in rows if selected[s.id].references.version and (
                    s.id == str(restore.installation) or selected[s.id].passport_id in owners
                    or any(use.owner == local.passport_id for use in selected[s.id].references.uses)
                )
            ), key=lambda s: s.id)
            for row in affected:
                await store.lock_reference_gate(restore.organization, UUID(row.id))
            changed = await store.organization_lock(key)
            scopes = []
            for row in affected:
                release = await store.handover_version(UUID(row.plugin_version_id), row.plugin_id, lock=True)
                if not release.schema_name or not row.is_field_loaded("created_at"):
                    raise ValueError("missing reference authority")
                (gate,) = await store.reference_gates(release.schema_name, restore.organization)
                if str(gate.organization_plugin_id) != row.id:
                    raise ValueError("foreign reference gate")
                minimum = 0
                period = row.updated_at or row.created_at
                if row.id == str(restore.installation):
                    minimum = restore.previous.epoch if restore.previous else 0
                    await store.update(
                        "organization_plugin", {"organization_id": key, "id": row.id},
                        {"updated_at": changed}, changed, None, type(self).__name__,
                    )
                    period = changed
                elif gate.state.current_state != "open" and gate.maintenance_operation_id != restore.operation:
                    raise ValueError("peer already held by another operation")
                await store.close_reference_gate(release.schema_name, gate, restore.operation, minimum_epoch=minimum)
                roles: tuple[Literal["owner", "consumer"], ...] = ()
                if selected[row.id].references.targets:
                    roles += ("owner",)
                if selected[row.id].references.uses:
                    roles += ("consumer",)
                party = ReferenceParticipant(restore.organization, UUID(row.id), UUID(release.id), release.sha256, period, roles)
                scopes.append((release.schema_name, ReferenceDomainInventoryParams(
                    participant=party, operation_id=restore.operation, epoch=max(gate.admission_epoch, minimum) + 1,
                )))
            return PrepareReferenceRestoreResult(scopes=tuple(scopes))
