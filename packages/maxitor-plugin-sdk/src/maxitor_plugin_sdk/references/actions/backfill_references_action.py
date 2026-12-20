"""Own the held local transaction used for the first adoption of protected references."""

from typing import Any, cast

from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox
from maxitor_plugin_sdk.references.actions.apply_reference_backfill_action import (
    ApplyReferenceBackfillAction,
    ApplyReferenceBackfillParams,
    ApplyReferenceBackfillResult,
)
from maxitor_plugin_sdk.references.reference_domain_inventory import ReferenceDomainInventoryParams
from maxitor_plugin_sdk.references.reference_inventory import ReferenceInventory
from maxitor_plugin_sdk.references.reference_maintenance_role import ReferenceMaintenanceRole
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain
from maxitor_plugin_sdk.references.storage.reference_maintenance_storage import MAINTENANCE, ReferenceMaintenanceStorage


class BackfillReferencesParams(ApplyReferenceBackfillParams):
    pass


class BackfillReferencesResult(ApplyReferenceBackfillResult):
    pass


@meta(description="Adopt authoritative domain identities without creating a business link", domain=ReferencesDomain)
@check_roles(ReferenceMaintenanceRole)
@connection(ReferenceMaintenanceStorage, key=MAINTENANCE, description="Isolated version binding for the held installation")
@depends(ApplyReferenceBackfillAction, mode=UseCase.include, description="Import proved identities on one local transaction")
class BackfillReferencesAction(BaseAction[BackfillReferencesParams, BackfillReferencesResult]):
    @regular_aspect("Reject foreign, duplicate or stale maintenance evidence")
    async def scope_aspect(
        self, params: BackfillReferencesParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        scope = params.domain.scope
        party = scope.participant
        imports_targets = bool(params.domain.targets or params.consumers)
        imports_slots = bool(params.domain.slots or params.owners)
        if (
            (imports_targets and "owner" not in party.roles)
            or (imports_slots and "consumer" not in party.roles)
            or len({slot.body.slot.id for slot in params.domain.slots}) != len(params.domain.slots)
        ):
            raise ValueError("invalid reference import roles or slots")
        entries: list[ReferenceDomainInventoryParams | ReferenceInventory] = [c.scope for c in params.consumers]
        entries.extend(params.owners)
        for entry in entries:
            if (
                entry.participant.organization_id != party.organization_id or entry.operation_id != scope.operation_id
                or entry.participant.installation_id == party.installation_id or entry.epoch < 1
            ):
                raise ValueError("wrong reference import scope")
        return {}

    @summary_aspect("Commit the exact inventory only when every protected slot is accounted for")
    async def apply_summary(
        self, params: BackfillReferencesParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> BackfillReferencesResult:
        store = cast(ReferenceMaintenanceStorage, connections[MAINTENANCE])
        async with store.isolated(params.domain.scope.participant):
            result = await box.run(ApplyReferenceBackfillAction, ApplyReferenceBackfillParams(
                domain=params.domain, consumers=params.consumers, owners=params.owners,
            ), {MAINTENANCE: store})
        return BackfillReferencesResult(targets=result.targets, slots=result.slots)
