"""The compliance record of one explicit resolution."""

from uuid import UUID

from pydantic import Field

from aoa.action_machine.model.base_event import BaseEvent


class EventDeliverySkippedEvent(BaseEvent):
    fact_id: UUID = Field(description="Permanent compliance record id")
    organization_id: UUID = Field(description="Organization whose administrator made the decision")
    actor_id: UUID = Field(description="Administrator")
    subscriber: str = Field(description="Recipient of the skipped event")
    position: int = Field(description="Resolved position")
    event_id: UUID = Field(description="Original event")
