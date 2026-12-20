"""Open only the selected held copies after the isolated SDK comparison succeeds."""

from typing import cast

from maxitor.core.plugins.installer_role import InstallerRole
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from maxitor_plugin_sdk.references.reference_domain_inventory import ReferenceDomainInventoryParams
from pydantic import Field

from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class CompleteReferenceRestoreParams(BaseParams):
    scopes: tuple[tuple[str, ReferenceDomainInventoryParams], ...] = Field(min_length=1, description="Privately reconciled selection and holds")


class CompleteReferenceRestoreResult(BaseResult):
    reopened: int = Field(description="Number of affected participants readmitted atomically")


@meta(description="Confirm the registry and epoch for each reconciled installation", domain=PluginsDomain)
@check_roles(InstallerRole)
@connection(PluginRegistryStorage, key=REGISTRY, description="Recheck the selection and open only verified holds")
class CompleteReferenceRestoreAction(BaseAction[CompleteReferenceRestoreParams, CompleteReferenceRestoreResult]):
    @summary_aspect("Re-read each selected period under the final guard and fence stale maintenance completions")
    async def reopen_summary(
        self, params: CompleteReferenceRestoreParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> CompleteReferenceRestoreResult:
        store = cast(PluginRegistryStorage, connections[REGISTRY])
        first = params.scopes[0][1]
        org = first.participant.organization_id
        async with store.transaction():
            await store.deployment_guard(organization=str(org))
            selected = {s.id: s for s in await store.selections(str(org))}
            for schema, scope in sorted(params.scopes, key=lambda item: item[1].participant.installation_id):
                party = scope.participant
                row = selected.get(str(party.installation_id))
                if party.organization_id != org or scope.operation_id != first.operation_id or not row:
                    raise ValueError("wrong maintenance scope")
                if (
                    row.plugin_version_id != str(party.release_id) or row.state.current_state not in ("enabled", "disabled")
                    or not row.is_field_loaded("created_at") or (row.updated_at or row.created_at) != party.period
                ):
                    raise ValueError("stale reference selection")
                release = await store.handover_version(party.release_id, row.plugin_id, lock=True)
                if release.schema_name != schema or release.sha256 != party.digest:
                    raise ValueError("stale reference release")
                await store.lock_reference_gate(org, party.installation_id)
                (gate,) = await store.reference_gates(schema, org)
                if (
                    gate.organization_plugin_id != party.installation_id or gate.maintenance_operation_id != scope.operation_id
                    or gate.admission_epoch != scope.epoch
                ):
                    raise ValueError("stale reference admission")
                await store.open_reference_gate(schema, gate)
        return CompleteReferenceRestoreResult(reopened=len(params.scopes))
