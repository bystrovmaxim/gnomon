"""Immutable editing intent and its durable local outcome."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Annotated
from uuid import UUID

from pydantic import Field

from aoa.action_machine.domain import (
    AssociationMany,
    AssociationOne,
    BaseCoreEntity,
    BaseStateEntity,
    Inverse,
    Lifecycle,
    NoInverse,
    value,
)
from aoa.action_machine.intents.entity import entity
from maxitor_plugin_sdk.references.model.reference_action_enum_entity import ReferenceActionEnumEntity
from maxitor_plugin_sdk.references.model.reference_attachment_core_entity import ReferenceAttachmentCoreEntity
from maxitor_plugin_sdk.references.model.reference_error_enum_entity import ReferenceErrorEnumEntity
from maxitor_plugin_sdk.references.model.reference_slot_core_entity import ReferenceSlotCoreEntity
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain

if TYPE_CHECKING:
    from maxitor_plugin_sdk.references.model.reference_step_core_entity import ReferenceStepCoreEntity


class ReferenceOperationStateEntity(BaseStateEntity):
    PREPARED = value(code="prepared", display_name="Prepared")
    SAVED = value(code="saved", display_name="Saved")
    CANCELLED = value(code="cancelled", display_name="Cancelled")


class ReferenceOperationLifecycle(Lifecycle[ReferenceOperationStateEntity]):
    _template = (
        Lifecycle()
        .state(ReferenceOperationStateEntity.PREPARED).to(ReferenceOperationStateEntity.SAVED, ReferenceOperationStateEntity.CANCELLED).initial()
        .state(ReferenceOperationStateEntity.SAVED).final()
        .state(ReferenceOperationStateEntity.CANCELLED).final()
    )


@entity(description="Immutable editing intent and its durable local outcome", domain=ReferencesDomain)
class ReferenceOperationCoreEntity(BaseCoreEntity):
    id: UUID = Field(description="Immutable record identity inside the organization")
    organization_id: UUID = Field(description="Organization owning this record")
    reference_slot: Annotated[AssociationOne[ReferenceSlotCoreEntity], Inverse(field_name="operations")] = Field(description="One slot addressed by the edit")
    subject_reference_attachment: Annotated[AssociationOne[ReferenceAttachmentCoreEntity], Inverse(field_name="subject_operations")] = Field(description="Proposed generation or the removed one on detach")
    previous_reference_attachment: Annotated[AssociationOne[ReferenceAttachmentCoreEntity] | None, Inverse(field_name="replacements")] = Field(description="Prior generation on replacement only")
    reference_action: Annotated[AssociationOne[ReferenceActionEnumEntity], NoInverse()] = Field(description="Requested local change")
    organization_code: str = Field(description="Address checked against the verified organization on every retry")
    expected_slot_version: int = Field(description="Slot version read by the initiating member")
    request_fingerprint: str = Field(description="Member request identity excluding transport credentials")
    state: ReferenceOperationLifecycle = Field(description="Durable local outcome")
    retry_count: int = Field(description="Automatic attempts consumed for the outstanding step")
    next_retry_at: datetime | None = Field(description="Time to resume unless completed or paused")
    last_error: Annotated[AssociationOne[ReferenceErrorEnumEntity] | None, NoInverse()] = Field(description="Last safe diagnostic code when a retry is pending")
    actor_id: UUID | None = Field(description="Member who initiated the operation, absent for imported evidence")
    resulting_slot_version: int | None = Field(description="Committed slot version even after later changes")
    steps: Annotated[AssociationMany[ReferenceStepCoreEntity], Inverse(field_name="reference_operation")] = Field(description="Every obligation created by this operation")
    created_at: datetime = Field(description="Time this record was written")
    updated_at: datetime | None = Field(description="Last mutation, absent until the first change")
