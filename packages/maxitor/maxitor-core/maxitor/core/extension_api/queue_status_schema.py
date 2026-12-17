"""Public queue counters for one organization, without the event body."""

from datetime import datetime
from uuid import UUID

from pydantic import Field

from aoa.action_machine.model.base_schema import BaseSchema


class QueueStatusSchema(BaseSchema):
    organization: UUID = Field(description="Organization owning this queue")
    subscriber: str = Field(description="Verified receiver")
    depth: int = Field(description="Outstanding events")
    age: int = Field(description="Seconds since acceptance of the first outstanding position")
    position: int = Field(description="First unresolved position")
    event_id: UUID = Field(description="Identity of this position")
    event: str = Field(description="Reviewed event type")
    attempts: int = Field(description="Failed attempts for this position")
    next_retry: datetime = Field(description="Earliest next attempt")
    error: str | None = Field(description="Safe last failure category")
    alarms: list[str] = Field(description="Thresholds reached")
