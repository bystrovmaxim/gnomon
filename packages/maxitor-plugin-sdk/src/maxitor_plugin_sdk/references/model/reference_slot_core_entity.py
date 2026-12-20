"""A versioned slot that persists when a reference is removed."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Annotated
from uuid import UUID

from pydantic import Field

from aoa.action_machine.domain import AssociationMany, AssociationOne, BaseCoreEntity, Inverse
from aoa.action_machine.intents.entity import entity
from maxitor_plugin_sdk.references.model.reference_source_core_entity import ReferenceSourceCoreEntity
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain

if TYPE_CHECKING:
    from maxitor_plugin_sdk.references.model.reference_attachment_core_entity import ReferenceAttachmentCoreEntity
    from maxitor_plugin_sdk.references.model.reference_operation_core_entity import ReferenceOperationCoreEntity


@entity(description="A versioned slot that persists when a reference is removed", domain=ReferencesDomain)
class ReferenceSlotCoreEntity(BaseCoreEntity):
    id: UUID = Field(description="Immutable record identity inside the organization")
    organization_id: UUID = Field(description="Organization owning this record")
    reference_source: Annotated[AssociationOne[ReferenceSourceCoreEntity], Inverse(field_name="slots")] = Field(description="The lifetime that owns this slot")
    relation: str = Field(description="Declared business relation")
    slot_key: str = Field(description="Stable key at this source")
    slot_version: int = Field(description="Local optimistic concurrency version")
    attachments: Annotated[AssociationMany[ReferenceAttachmentCoreEntity], Inverse(field_name="reference_slot")] = Field(description="All attempted generations, including historical uses")
    operations: Annotated[AssociationMany[ReferenceOperationCoreEntity], Inverse(field_name="reference_slot")] = Field(description="All edits to this slot")
    created_at: datetime = Field(description="Time this record was written")
    updated_at: datetime | None = Field(description="Last mutation, absent until the first change")
