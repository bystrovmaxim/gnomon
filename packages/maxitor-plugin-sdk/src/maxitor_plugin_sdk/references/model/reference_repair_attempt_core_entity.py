"""Append-only evidence of a repair attempt."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import Field

from aoa.action_machine.domain import AssociationOne, BaseCoreEntity, NoInverse
from aoa.action_machine.intents.entity import entity
from maxitor_plugin_sdk.references.model.reference_outcome_enum_entity import ReferenceOutcomeEnumEntity
from maxitor_plugin_sdk.references.model.reference_reason_enum_entity import ReferenceReasonEnumEntity
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain


@entity(description="One evaluated repair, including a refusal", domain=ReferencesDomain)
class ReferenceRepairAttemptCoreEntity(BaseCoreEntity):
    id: UUID = Field(description="Immutable record identity inside the organization")
    organization_id: UUID = Field(description="Organization owning the local record")
    owner_organization_plugin_id: UUID = Field(description="Continuous owner installation")
    consumer_organization_plugin_id: UUID = Field(description="Continuous consumer installation")
    reference_operation_id: UUID = Field(description="Operation at the initiating consumer")
    reference_attachment_id: UUID = Field(description="Exact attachment generation at the consumer")
    actor_id: UUID = Field(description="Administrator requesting the repair")
    attempt_id: UUID = Field(description="Request identity scoped to these installations")
    reference_reason: Annotated[AssociationOne[ReferenceReasonEnumEntity], NoInverse()] = Field(
        description="Operator's declared reason"
    )
    reason: str = Field(min_length=1, max_length=256, description="Reviewed operator reason without request credentials")
    observed_decision: str = Field(description="Decision observed before the intervention")
    reference_outcome: Annotated[AssociationOne[ReferenceOutcomeEnumEntity], NoInverse()] = Field(
        description="Recorded outcome of the request"
    )
    created_at: datetime = Field(description="Time this record was written")
    updated_at: datetime | None = Field(description="Last mutation, absent until the first change")
