"""Drain the local installation before issuing a maintenance epoch."""

from typing import cast
from uuid import UUID

from pydantic import Field

from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox
from maxitor_plugin_sdk.references.reference_maintenance_role import ReferenceMaintenanceRole
from maxitor_plugin_sdk.references.reference_participant import ReferenceParticipant
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain
from maxitor_plugin_sdk.references.storage.reference_maintenance_storage import MAINTENANCE, ReferenceMaintenanceStorage


class HoldReferenceAdmissionParams(BaseParams):
    participant: ReferenceParticipant = Field(description="Exact installation and release under maintenance")
    operation_id: UUID = Field(description="Maintenance operation retaining authority until verification")
    epoch: int = Field(ge=0, description="Last observed admission epoch")


class HoldReferenceAdmissionResult(BaseResult):
    epoch: int = Field(description="Epoch issued under the exclusive lock")


@meta(description="Wait for local writers and close the affected reference gate", domain=ReferencesDomain)
@check_roles(ReferenceMaintenanceRole)
@connection(ReferenceMaintenanceStorage, key=MAINTENANCE, description="Isolated, privileged admission binding")
class HoldReferenceAdmissionAction(BaseAction[HoldReferenceAdmissionParams, HoldReferenceAdmissionResult]):
    @summary_aspect("Acquire the exclusive gate and fence the prior activation")
    async def hold_summary(
        self, params: HoldReferenceAdmissionParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> HoldReferenceAdmissionResult:
        store = cast(ReferenceMaintenanceStorage, connections[MAINTENANCE])
        party = params.participant
        async with store.isolated(party):
            held = await store.hold(party.organization_id, party.installation_id, params.epoch, params.operation_id)
        return HoldReferenceAdmissionResult(epoch=held.admission_epoch)
