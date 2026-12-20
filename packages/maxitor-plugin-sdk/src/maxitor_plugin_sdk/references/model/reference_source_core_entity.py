"""A durable source lifetime in a consumer installation."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Annotated
from uuid import UUID

from pydantic import Field

from aoa.action_machine.domain import AssociationMany, BaseCoreEntity, Inverse
from aoa.action_machine.intents.entity import entity
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain

if TYPE_CHECKING:
    from maxitor_plugin_sdk.references.model.reference_slot_core_entity import ReferenceSlotCoreEntity


@entity(description="A durable source lifetime in a consumer installation", domain=ReferencesDomain)
class ReferenceSourceCoreEntity(BaseCoreEntity):
    id: UUID = Field(description="Immutable record identity inside the organization")
    organization_id: UUID = Field(description="Organization owning this record")
    consumer_organization_plugin_id: UUID = Field(description="Source installation in the organization")
    source_type: str = Field(description="Declared type of the source")
    source_key: str = Field(description="Opaque business key, preserved across edits")
    closed_at: datetime | None = Field(description="Instant the lifetime was retired, absent for a live source")
    slots: Annotated[AssociationMany[ReferenceSlotCoreEntity], Inverse(field_name="reference_source")] = Field(description="All stable slots of this source, including empty slots")
    created_at: datetime = Field(description="Time this record was written")
    updated_at: datetime | None = Field(description="Last mutation, absent until the first change")
