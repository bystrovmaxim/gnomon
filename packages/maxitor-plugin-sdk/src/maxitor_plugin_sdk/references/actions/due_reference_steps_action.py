"""List a bounded batch of eligible work before allocating one connection per recovery attempt."""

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
from maxitor_plugin_sdk.references.actions.reconcile_reference_action import ReconcileReferenceParams
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain
from maxitor_plugin_sdk.references.storage.reference_consumer_storage import CONSUMER, ReferenceConsumerStorage
from maxitor_plugin_sdk.roles import ServiceRole


class DueReferenceStepsParams(BaseParams):
    retry: bool = Field(default=False, description="Include work awaiting an explicit recovery sweep")


class DueReferenceStepsResult(BaseResult):
    pending: tuple[ReconcileReferenceParams, ...] = Field(description="Due identities in scheduling order")


@meta(description="Find pending consumer steps without executing any member edit", domain=ReferencesDomain)
@check_roles(ServiceRole)
@connection(ReferenceConsumerStorage, key=CONSUMER, description="Local recovery schedule")
class DueReferenceStepsAction(BaseAction[DueReferenceStepsParams, DueReferenceStepsResult]):
    @summary_aspect("Select at most 32 due obligations from currently admitted installations")
    async def recovery_summary(self, params: DueReferenceStepsParams, state: BaseState, box: ToolsBox, connections: Connections) -> DueReferenceStepsResult:
        store = cast(ReferenceConsumerStorage, connections[CONSUMER])
        rows = await store.due_reference_steps(32, params.retry)
        return DueReferenceStepsResult(pending=tuple(ReconcileReferenceParams(
            organization_id=row.organization_id,
            consumer_organization_plugin_id=row.reference_operation.reference_slot.reference_source.consumer_organization_plugin_id,
            operation_id=cast(UUID, row.reference_operation.id), generation=cast(UUID, row.reference_attachment.id),
            step_id=row.id, retry=params.retry,
        ) for row in rows))
