"""Fence a consumer cancellation against a concurrently committing save."""

from datetime import UTC, datetime
from typing import Any, cast
from uuid import UUID

from pydantic import Field

from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox
from maxitor_plugin_sdk.check_installation_write_action import (
    CheckInstallationWriteAction,
    CheckInstallationWriteParams,
)
from maxitor_plugin_sdk.installation_write_storage import WRITE
from maxitor_plugin_sdk.references.model.reference_operation_core_entity import ReferenceOperationCoreEntity
from maxitor_plugin_sdk.references.reference_change import ReferenceChange
from maxitor_plugin_sdk.references.reference_refusal_error import ReferenceRefusalError
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain
from maxitor_plugin_sdk.references.storage.reference_consumer_storage import CONSUMER
from maxitor_plugin_sdk.references.storage.reference_consumer_storage_wrapper import ReferenceConsumerStorageWrapper
from maxitor_plugin_sdk.roles import MemberRole, ServiceRole


class CancelReferenceAttemptParams(BaseParams):
    organization_id: UUID = Field(description="Verified organization")
    consumer_organization_plugin_id: UUID = Field(description="Original consumer")
    operation_id: UUID = Field(description="Exact operation")
    generation: UUID = Field(description="Only the original proposed generation")
    claim_id: UUID | None = Field(default=None, description="Current scheduling claim for a recovery worker")


class CancelReferenceAttemptResult(BaseResult):
    change: ReferenceChange = Field(description="Irrevocable local result, including a concurrent successful save")


@meta(description="Cancel an intent only after excluding a concurrent local commit", domain=ReferencesDomain)
@check_roles(MemberRole, ServiceRole)
@connection(ReferenceConsumerStorageWrapper, key=CONSUMER, description="Existing transaction")
@depends(CheckInstallationWriteAction, mode=UseCase.include, description="Verify the signed installation under the organization lock")
class CancelReferenceAttemptAction(BaseAction[CancelReferenceAttemptParams, CancelReferenceAttemptResult]):
    @result_instance("attempt", ReferenceOperationCoreEntity, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Take admission, source, slot and operation locks before re-reading the terminal decision")
    async def attempt_aspect(self, params: CancelReferenceAttemptParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        store = cast(ReferenceConsumerStorageWrapper, connections[CONSUMER])
        org, consumer = params.organization_id, params.consumer_organization_plugin_id
        admission = await store.reference_admission(org, consumer)
        attempts = await store.reference_operations(org, params.operation_id, generation=params.generation)
        if not admission or admission.state.current_state != "open" or not attempts:
            raise ReferenceRefusalError("evidence_missing", 409)
        await box.run(CheckInstallationWriteAction, CheckInstallationWriteParams(
            organization_id=org, installation_id=consumer,
        ), {WRITE: store})
        source_id = cast(UUID, attempts[0].reference_slot.reference_source.id)
        slot_id = cast(UUID, attempts[0].reference_slot.id)
        source = await store.reference_source(org, consumer, source_id, lock=True)
        slots = await store.reference_slots(org, source_id, slot_id, lock=True)
        rows = await store.reference_operations(org, params.operation_id, slot=slot_id, lock=True)
        if not source or not slots or not rows or rows[0].subject_reference_attachment.id != params.generation:
            raise ReferenceRefusalError("evidence_missing", 409)
        if params.claim_id:
            steps = await store.reference_steps(org, params.operation_id, lock=True)
            if not any(
                row.reference_step.code == "reserve" and row.claim_id == params.claim_id
                and row.claim_expires_at and row.claim_expires_at > datetime.now(UTC)
                for row in steps
            ):
                raise ReferenceRefusalError("not_due", 409)
        return {"attempt": rows[0]}

    @summary_aspect("Persist a cancellation even if no owner reply arrived, never cancel a saved generation")
    async def cancel_summary(self, params: CancelReferenceAttemptParams, state: BaseState, box: ToolsBox, connections: Connections) -> CancelReferenceAttemptResult:
        store = cast(ReferenceConsumerStorageWrapper, connections[CONSUMER])
        operation = cast(ReferenceOperationCoreEntity, state["attempt"])
        if operation.state.current_state == "prepared":
            await store.change_reference_attachment(
                operation.organization_id, cast(UUID, operation.reference_slot.id), params.generation, "proposed", "abandoned"
            )
            await store.finish_reference_operation(operation.organization_id, operation.id, "cancelled", None)
            await store.add_reference_step(operation.organization_id, operation.id, params.generation, "cancel")
        return CancelReferenceAttemptResult(change=ReferenceChange(
            operation_id=operation.id, generation=params.generation,
            outcome="saved" if operation.state.current_state == "saved" else "cancelled",
            slot_version=operation.resulting_slot_version,
        ))
