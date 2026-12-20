"""One generation of an attachment to a specific external lifetime."""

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
    value,
)
from aoa.action_machine.intents.entity import entity
from maxitor_plugin_sdk.references.model.reference_slot_core_entity import ReferenceSlotCoreEntity
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain

if TYPE_CHECKING:
    from maxitor_plugin_sdk.references.model.reference_operation_core_entity import ReferenceOperationCoreEntity
    from maxitor_plugin_sdk.references.model.reference_step_core_entity import ReferenceStepCoreEntity


class ReferenceAttachmentStateEntity(BaseStateEntity):
    PROPOSED = value(code="proposed", display_name="Proposed")
    CURRENT = value(code="current", display_name="Current")
    ABANDONED = value(code="abandoned", display_name="Abandoned")
    REMOVED = value(code="removed", display_name="Removed")


class ReferenceAttachmentLifecycle(Lifecycle[ReferenceAttachmentStateEntity]):
    _template = (
        Lifecycle()
        .state(ReferenceAttachmentStateEntity.PROPOSED).to(ReferenceAttachmentStateEntity.CURRENT, ReferenceAttachmentStateEntity.ABANDONED).initial()
        .state(ReferenceAttachmentStateEntity.CURRENT).to(ReferenceAttachmentStateEntity.REMOVED).intermediate()
        .state(ReferenceAttachmentStateEntity.ABANDONED).final()
        .state(ReferenceAttachmentStateEntity.REMOVED).final()
    )


@entity(description="One generation of an attachment to a specific external lifetime", domain=ReferencesDomain)
class ReferenceAttachmentCoreEntity(BaseCoreEntity):
    id: UUID = Field(description="Immutable record identity inside the organization")
    organization_id: UUID = Field(description="Organization owning this record")
    reference_slot: Annotated[AssociationOne[ReferenceSlotCoreEntity], Inverse(field_name="attachments")] = Field(description="Stable slot of this generation")
    owner_organization_plugin_id: UUID = Field(description="Exact installation observed when reserving")
    owner_passport_id: str = Field(description="Provider identity used for fresh routing after restart")
    target_type: str = Field(description="Owner's declared target type")
    target_key: str = Field(description="Opaque target key")
    reference_target_id: UUID = Field(description="Exact lifetime in the owner's local store")
    state: ReferenceAttachmentLifecycle = Field(description="Proposal, current link, abandonment or removal")
    subject_operations: Annotated[AssociationMany[ReferenceOperationCoreEntity], Inverse(field_name="subject_reference_attachment")] = Field(description="Operations acting on this generation")
    replacements: Annotated[AssociationMany[ReferenceOperationCoreEntity], Inverse(field_name="previous_reference_attachment")] = Field(description="Later requests that would replace this generation")
    steps: Annotated[AssociationMany[ReferenceStepCoreEntity], Inverse(field_name="reference_attachment")] = Field(description="Requests to this generation's owner")
    created_at: datetime = Field(description="Time this record was written")
    updated_at: datetime | None = Field(description="Last mutation, absent until the first change")
