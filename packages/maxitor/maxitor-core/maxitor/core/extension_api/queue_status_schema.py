"""Public queue counters for one organization, without the event body."""

from datetime import datetime
from typing import Self
from uuid import UUID

from maxitor.core.extension_api.target_params import TargetParams
from pydantic import Field, field_validator, model_validator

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
    writer: str = Field(default="", description="Verified writer of the first unresolved event")
    in_flight: bool = Field(default=False, description="An attempt was dispatched and has no confirmed outcome")
    can_skip: bool = Field(
        default=False, description="The current head has evidence of a failed send and may be reviewed"
    )
    head: TargetParams | None = Field(
        default=None, exclude=True, repr=False, description="Private evidence for a fresh authority check"
    )

    @field_validator("error")
    @classmethod
    def safe_error(cls, value: str | None) -> str | None:
        allowed = (
            "offline",
            "incompatible",
            "unavailable",
            "invalid_receipt",
            "timeout",
            "receiver_unavailable",
            "ended",
            "revoked",
        )
        return value if value in allowed else None

    @model_validator(mode="after")
    def matching_head(self) -> Self:
        if self.head is not None and (
            self.head.organization,
            self.head.subscriber,
            self.head.writer,
            self.head.event,
        ) != (self.organization, self.subscriber, self.writer, self.event):
            raise ValueError("inconsistent private head evidence")
        return self
