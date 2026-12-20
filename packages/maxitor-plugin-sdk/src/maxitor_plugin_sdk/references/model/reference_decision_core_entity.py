"""Append-only evidence of a decision."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import Field

from aoa.action_machine.domain import AssociationOne, BaseCoreEntity, NoInverse
from aoa.action_machine.intents.entity import entity
from maxitor_plugin_sdk.references.model.reference_outcome_enum_entity import ReferenceOutcomeEnumEntity
from maxitor_plugin_sdk.references.model.reference_step_enum_entity import ReferenceStepEnumEntity
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain


@entity(description="Owner response retained independently of a protection", domain=ReferencesDomain)
class ReferenceDecisionCoreEntity(BaseCoreEntity):
    id: UUID = Field(description="Immutable record identity inside the organization")
    organization_id: UUID = Field(description="Organization owning the local record")
    owner_organization_plugin_id: UUID = Field(description="Continuous owner installation")
    consumer_organization_plugin_id: UUID = Field(description="Continuous consumer installation")
    reference_operation_id: UUID = Field(description="Operation at the initiating consumer")
    reference_attachment_id: UUID = Field(description="Exact attachment generation at the consumer")
    reference_step: Annotated[AssociationOne[ReferenceStepEnumEntity], NoInverse()] = Field(
        description="Durable step for which the response was recorded"
    )
    request_fingerprint: str = Field(description="Digest of business inputs excluding the credential and route")
    reference_outcome: Annotated[AssociationOne[ReferenceOutcomeEnumEntity], NoInverse()] = Field(
        description="Recorded outcome of the request"
    )
    created_at: datetime = Field(description="Time this record was written")
    updated_at: datetime | None = Field(description="Last mutation, absent until the first change")
