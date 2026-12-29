"""Reopen only a verified surviving installation held by this operation."""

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


class ResumeReferenceAdmissionParams(BaseParams):
    participant: ReferenceParticipant = Field(description="Verified surviving release")
    operation_id: UUID = Field(description="Maintenance operation that acquired the hold")
    epoch: int = Field(ge=1, description="Exact held epoch")


class ResumeReferenceAdmissionResult(BaseResult):
    epoch: int = Field(description="Next open admission epoch")


@meta(description="Release one temporary reference hold after a verified decision", domain=ReferencesDomain)
@check_roles(ReferenceMaintenanceRole)
@connection(ReferenceMaintenanceStorage, key=MAINTENANCE, description="Isolated privileged admission binding")
class ResumeReferenceAdmissionAction(BaseAction[ResumeReferenceAdmissionParams, ResumeReferenceAdmissionResult]):
    @summary_aspect("Compare operation and epoch before releasing the local hold")
    async def resume_summary(
        self, params: ResumeReferenceAdmissionParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> ResumeReferenceAdmissionResult:
        store = cast(ReferenceMaintenanceStorage, connections[MAINTENANCE])
        async with store.isolated(params.participant):
            await store.resume(params.participant, params.operation_id, params.epoch)
        return ResumeReferenceAdmissionResult(epoch=params.epoch + 1)
