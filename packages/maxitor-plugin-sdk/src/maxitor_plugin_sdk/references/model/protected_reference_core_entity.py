"""One attachment generation protecting one local lifetime."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import Field

from aoa.action_machine.domain import AssociationOne, BaseCoreEntity, BaseStateEntity, Inverse, Lifecycle, value
from aoa.action_machine.intents.entity import entity
from maxitor_plugin_sdk.references.model.reference_target_core_entity import ReferenceTargetCoreEntity
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain


class ProtectedReferenceStateEntity(BaseStateEntity):
    RESERVED = value(code="reserved", display_name="Reserved")
    CONFIRMED = value(code="confirmed", display_name="Confirmed")
    CANCELLED = value(code="cancelled", display_name="Cancelled")
    RELEASED = value(code="released", display_name="Released")


class ProtectedReferenceLifecycle(Lifecycle[ProtectedReferenceStateEntity]):
    _template = (
        Lifecycle()
        .state(ProtectedReferenceStateEntity.RESERVED)
        .to(ProtectedReferenceStateEntity.CONFIRMED, ProtectedReferenceStateEntity.CANCELLED, ProtectedReferenceStateEntity.RELEASED)
        .initial()
        .state(ProtectedReferenceStateEntity.CONFIRMED).to(ProtectedReferenceStateEntity.RELEASED).intermediate()
        .state(ProtectedReferenceStateEntity.CANCELLED).final()
        .state(ProtectedReferenceStateEntity.RELEASED).final()
    )


@entity(description="One consumer generation protected by a target owner", domain=ReferencesDomain)
class ProtectedReferenceCoreEntity(BaseCoreEntity):
    id: UUID = Field(description="Immutable record identity inside the organization")
    organization_id: UUID = Field(description="Organization owning the local record")
    reference_target: Annotated[
        AssociationOne[ReferenceTargetCoreEntity], Inverse(field_name="protected_references")
    ] = Field(description="The exact local target lifetime")
    consumer_organization_plugin_id: UUID = Field(description="Continuous source installation")
    reference_source_id: UUID = Field(description="Lifetime of the business source in its own store")
    reference_slot_id: UUID = Field(description="Stable source slot for the relation")
    reference_attachment_id: UUID = Field(description="One generation of the attachment")
    reference_operation_id: UUID = Field(description="Consumer operation that originated the reservation")
    state: ProtectedReferenceLifecycle = Field(description="Reservation, confirmation or terminal settlement")
    source_type: str = Field(description="Declared public source type")
    source_key: str = Field(description="Case-sensitive public source key")
    relation: str = Field(description="Declared reason for this reference")
    slot_key: str = Field(description="Stable key at the source, independent of display order")
    created_at: datetime = Field(description="Time this record was written")
    updated_at: datetime | None = Field(description="Last mutation, absent until the first change")


ReferenceTargetCoreEntity.model_rebuild(_types_namespace=globals())
