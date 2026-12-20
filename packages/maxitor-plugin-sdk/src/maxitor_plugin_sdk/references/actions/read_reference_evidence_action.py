"""Read the committed consumer outcome without accepting a caller-supplied assertion."""

from typing import Any, Literal, cast
from uuid import UUID

from pydantic import Field

from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox
from maxitor_plugin_sdk.references.model.reference_attachment_core_entity import ReferenceAttachmentCoreEntity
from maxitor_plugin_sdk.references.model.reference_operation_core_entity import (
    ReferenceOperationCoreEntity,
)
from maxitor_plugin_sdk.references.model.reference_slot_core_entity import ReferenceSlotCoreEntity
from maxitor_plugin_sdk.references.model.reference_source_core_entity import ReferenceSourceCoreEntity
from maxitor_plugin_sdk.references.reference_object import ReferenceObject
from maxitor_plugin_sdk.references.reference_refusal_error import ReferenceRefusalError
from maxitor_plugin_sdk.references.reference_settlement import ReferenceSettlement
from maxitor_plugin_sdk.references.reference_slot import ReferenceSlot
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain
from maxitor_plugin_sdk.references.storage.reference_consumer_storage import CONSUMER
from maxitor_plugin_sdk.references.storage.reference_consumer_storage_wrapper import ReferenceConsumerStorageWrapper
from maxitor_plugin_sdk.roles import AdministratorRole, ServiceRole


class ReadReferenceEvidenceParams(BaseParams):
    organization_id: UUID = Field(description="Verified organization")
    consumer_organization_plugin_id: UUID = Field(description="Installation that recorded the operation")
    operation_id: UUID = Field(description="Operation requiring settlement")
    generation: UUID = Field(description="Exact generation for this step")
    step: Literal["confirm", "cancel", "release"] = Field(description="Settlement being requested")


class ReadReferenceEvidenceResult(BaseResult):
    organization_code: str = Field(description="Current service address to verify against the recorded identity")
    organization_id: UUID = Field(description="Source organization")
    consumer_organization_plugin_id: UUID = Field(description="Source installation")
    owner_organization_plugin_id: UUID = Field(description="Original target installation")
    owner_passport_id: str = Field(description="Provider to resolve again on every retry")
    settlement: ReferenceSettlement = Field(description="Original identities with the irreversible local result")
    removal_proven: bool = Field(description="The saved generation has a separate committed removal")


@meta(description="Derive service proof from the durable consumer transaction", domain=ReferencesDomain)
@check_roles(ServiceRole, AdministratorRole)
@connection(ReferenceConsumerStorageWrapper, key=CONSUMER, description="Locked local operation and generations")
class ReadReferenceEvidenceAction(BaseAction[ReadReferenceEvidenceParams, ReadReferenceEvidenceResult]):
    @result_instance("operation", ReferenceOperationCoreEntity, required=True)  # type: ignore[untyped-decorator]
    @result_instance("source", ReferenceSourceCoreEntity, required=True)  # type: ignore[untyped-decorator]
    @result_instance("slot", ReferenceSlotCoreEntity, required=True)  # type: ignore[untyped-decorator]
    @result_instance("attachment", ReferenceAttachmentCoreEntity, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Match the obligation to the exact local source, slot and historical generation")
    async def evidence_aspect(self, params: ReadReferenceEvidenceParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        store = cast(ReferenceConsumerStorageWrapper, connections[CONSUMER])
        organization, consumer = params.organization_id, params.consumer_organization_plugin_id
        admission = await store.reference_admission(organization, consumer)
        attempts = await store.reference_operations(organization, params.operation_id, generation=params.generation)
        if not admission or admission.state.current_state != "open" or len(attempts) != 1:
            raise ReferenceRefusalError("evidence_missing", 409)
        operation = attempts[0]
        slot_id = cast(UUID, operation.reference_slot.id)
        source_id = cast(UUID, operation.reference_slot.reference_source.id)
        source = await store.reference_source(organization, consumer, source_id)
        slots = await store.reference_slots(organization, source_id, slot_id)
        attachment = await store.reference_attachment(organization, slot_id, params.generation)
        steps = await store.reference_steps(organization, operation.id)
        if not source or not slots or not attachment or not any(
            step.reference_step.code == params.step and step.reference_attachment.id == params.generation for step in steps
        ):
            raise ReferenceRefusalError("evidence_missing", 409)
        return {"operation": operation, "source": source, "slot": slots[0], "attachment": attachment}

    @result_instance("operation", ReferenceOperationCoreEntity, required=True)  # type: ignore[untyped-decorator]
    @result_instance("source", ReferenceSourceCoreEntity, required=True)  # type: ignore[untyped-decorator]
    @result_instance("slot", ReferenceSlotCoreEntity, required=True)  # type: ignore[untyped-decorator]
    @result_instance("attachment", ReferenceAttachmentCoreEntity, required=True)  # type: ignore[untyped-decorator]
    @result_instance("origin", UUID, required=True)  # type: ignore[untyped-decorator]
    @result_instance("removed", bool, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Require irrevocable cancellation or a save and its exact successor for a release")
    async def proof_aspect(self, params: ReadReferenceEvidenceParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        store = cast(ReferenceConsumerStorageWrapper, connections[CONSUMER])
        operation = cast(ReferenceOperationCoreEntity, state["operation"])
        attachment = cast(ReferenceAttachmentCoreEntity, state["attachment"])
        slot = cast(ReferenceSlotCoreEntity, state["slot"])
        attempts = await store.reference_operations(params.organization_id, slot=slot.id, generation=params.generation)
        origins = [row for row in attempts if row.reference_action.code != "detach" and row.subject_reference_attachment.id == params.generation]
        if len(origins) != 1:
            raise ReferenceRefusalError("evidence_missing", 409)
        origin = origins[0]
        if params.step == "cancel":
            if origin.id != operation.id or origin.state.current_state != "cancelled" or attachment.state.current_state != "abandoned":
                raise ReferenceRefusalError("evidence_missing", 409)
            return {**state, "origin": origin.id, "removed": False}
        if origin.state.current_state != "saved" or attachment.state.current_state not in ("current", "removed"):
            raise ReferenceRefusalError("evidence_missing", 409)
        later = [
            row for row in attempts if row.state.current_state == "saved"
            and row.expected_slot_version == origin.resulting_slot_version
            and (row.reference_action.code == "detach" or (
                row.previous_reference_attachment and row.previous_reference_attachment.id == params.generation
            ))
        ]
        removed = attachment.state.current_state == "removed" and len(later) == 1
        if params.step == "release":
            if not removed or later[0].id != operation.id:
                raise ReferenceRefusalError("evidence_missing", 409)
        elif operation.id != origin.id:
            raise ReferenceRefusalError("evidence_missing", 409)
        return {**state, "origin": origin.id, "removed": removed}

    @summary_aspect("Keep the saved version and identities even if the slot has since changed")
    async def evidence_summary(self, params: ReadReferenceEvidenceParams, state: BaseState, box: ToolsBox, connections: Connections) -> ReadReferenceEvidenceResult:
        operation = cast(ReferenceOperationCoreEntity, state["operation"])
        source = cast(ReferenceSourceCoreEntity, state["source"])
        slot = cast(ReferenceSlotCoreEntity, state["slot"])
        target = cast(ReferenceAttachmentCoreEntity, state["attachment"])
        proof = ReferenceSettlement(
            operation_id=operation.id, originating_operation_id=cast(UUID, state["origin"]), generation=target.id,
            source=ReferenceObject(type=source.source_type, key=source.source_key, lifetime=source.id),
            target=ReferenceObject(type=target.target_type, key=target.target_key, lifetime=target.reference_target_id),
            relation=slot.relation, slot=ReferenceSlot(id=slot.id, key=slot.slot_key, version=operation.expected_slot_version),
            outcome="saved" if params.step == "confirm" else "removed" if params.step == "release" else "cancelled",
            resulting_slot_version=operation.resulting_slot_version,
        )
        return ReadReferenceEvidenceResult(
            organization_code=operation.organization_code, organization_id=params.organization_id,
            consumer_organization_plugin_id=params.consumer_organization_plugin_id,
            owner_organization_plugin_id=target.owner_organization_plugin_id, owner_passport_id=target.owner_passport_id,
            settlement=proof, removal_proven=bool(state["removed"]),
        )
