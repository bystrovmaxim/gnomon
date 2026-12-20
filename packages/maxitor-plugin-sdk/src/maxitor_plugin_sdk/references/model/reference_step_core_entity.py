"""An individual owner request with a durable scheduling claim."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import Field

from aoa.action_machine.domain import AssociationOne, BaseCoreEntity, Inverse, NoInverse
from aoa.action_machine.intents.entity import entity
from maxitor_plugin_sdk.references.model.reference_attachment_core_entity import ReferenceAttachmentCoreEntity
from maxitor_plugin_sdk.references.model.reference_operation_core_entity import ReferenceOperationCoreEntity
from maxitor_plugin_sdk.references.model.reference_slot_core_entity import ReferenceSlotCoreEntity
from maxitor_plugin_sdk.references.model.reference_source_core_entity import ReferenceSourceCoreEntity
from maxitor_plugin_sdk.references.model.reference_step_enum_entity import ReferenceStepEnumEntity
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain


@entity(description="An individual owner request with a durable scheduling claim", domain=ReferencesDomain)
class ReferenceStepCoreEntity(BaseCoreEntity):
    id: UUID = Field(description="Immutable record identity inside the organization")
    organization_id: UUID = Field(description="Organization owning this record")
    reference_operation: Annotated[AssociationOne[ReferenceOperationCoreEntity], Inverse(field_name="steps")] = Field(description="Operation that must settle")
    reference_attachment: Annotated[AssociationOne[ReferenceAttachmentCoreEntity], Inverse(field_name="steps")] = Field(description="Generation that must settle")
    reference_step: Annotated[AssociationOne[ReferenceStepEnumEntity], NoInverse()] = Field(description="Request to the owner")
    acknowledged_at: datetime | None = Field(description="Completion time under the original step identity")
    claim_id: UUID | None = Field(description="Worker permitted to record the response")
    claim_expires_at: datetime | None = Field(description="Time after which another worker can replace the claim")
    created_at: datetime = Field(description="Time this record was written")
    updated_at: datetime | None = Field(description="Last mutation, absent until the first change")


ReferenceSourceCoreEntity.model_rebuild(_types_namespace=globals())
ReferenceSlotCoreEntity.model_rebuild(_types_namespace=globals())
ReferenceAttachmentCoreEntity.model_rebuild(_types_namespace=globals())
ReferenceOperationCoreEntity.model_rebuild(_types_namespace=globals())
ReferenceStepCoreEntity.model_rebuild(_types_namespace=globals())
