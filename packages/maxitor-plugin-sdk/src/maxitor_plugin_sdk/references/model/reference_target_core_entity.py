"""An owner object keeps its identity across edits but never across a removal."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Annotated
from uuid import UUID

from pydantic import Field

from aoa.action_machine.domain import AssociationMany, BaseCoreEntity, Inverse
from aoa.action_machine.intents.entity import entity
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain

if TYPE_CHECKING:
    from maxitor_plugin_sdk.references.model.protected_reference_core_entity import ProtectedReferenceCoreEntity


@entity(description="One published lifetime of a public target", domain=ReferencesDomain)
class ReferenceTargetCoreEntity(BaseCoreEntity):
    id: UUID = Field(description="Immutable record identity inside the organization")
    organization_id: UUID = Field(description="Organization owning the local record")
    owner_organization_plugin_id: UUID = Field(description="Installation publishing the target")
    target_type: str = Field(description="Public type declared in the owner's passport")
    target_key: str = Field(description="Case-sensitive public key of the object")
    closed_at: datetime | None = Field(description="Removal time, absent during this lifetime")
    protected_references: Annotated[
        AssociationMany[ProtectedReferenceCoreEntity], Inverse(field_name="reference_target")
    ] = Field(description="All generations pointing at this target, including settled generations")
    created_at: datetime = Field(description="Time this record was written")
    updated_at: datetime | None = Field(description="Last mutation, absent until the first change")
