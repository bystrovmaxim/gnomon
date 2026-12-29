"""Read the local admission epoch without pausing any participant."""

from typing import cast

from pydantic import Field

from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox
from maxitor_plugin_sdk.references.model.reference_admission_core_entity import ReferenceAdmissionCoreEntity
from maxitor_plugin_sdk.references.reference_maintenance_role import ReferenceMaintenanceRole
from maxitor_plugin_sdk.references.reference_participant import ReferenceParticipant
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain
from maxitor_plugin_sdk.references.storage.reference_maintenance_storage import MAINTENANCE, ReferenceMaintenanceStorage


class ReadReferenceAdmissionParams(BaseParams):
    participant: ReferenceParticipant = Field(description="Exact reviewed participant")


class ReadReferenceAdmissionResult(BaseResult):
    gate: ReferenceAdmissionCoreEntity = Field(description="Current admission state for this participant")


@meta(description="Observe one reference admission epoch", domain=ReferencesDomain)
@check_roles(ReferenceMaintenanceRole)
@connection(ReferenceMaintenanceStorage, key=MAINTENANCE, description="Isolated admission binding")
class ReadReferenceAdmissionAction(BaseAction[ReadReferenceAdmissionParams, ReadReferenceAdmissionResult]):
    @summary_aspect("Read the release's own admission record from an immutable snapshot")
    async def read_summary(
        self, params: ReadReferenceAdmissionParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> ReadReferenceAdmissionResult:
        store = cast(ReferenceMaintenanceStorage, connections[MAINTENANCE])
        async with store.isolated(params.participant, read_only=True):
            return ReadReferenceAdmissionResult(gate=await store.observed_admission(params.participant))
