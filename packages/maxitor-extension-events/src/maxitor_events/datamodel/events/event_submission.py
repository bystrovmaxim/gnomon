"""A stable decision for one event, shared by every retry of its id."""

from datetime import datetime
from uuid import UUID

from maxitor_events.events_domain import EventsDomain
from pydantic import Field

from aoa.action_machine.domain import BaseCoreEntity
from aoa.action_machine.intents.entity import entity


@entity(description="One durable intake decision per event.", domain=EventsDomain)
class EventSubmissionCoreEntity(BaseCoreEntity):
    id: UUID = Field(description="Event identity assigned by the originating action logger.")
    position: int = Field(description="Intake order with gaps allowed after retries.")
    writer_key: str = Field(description="Verified plugin passport id or core.")
    writer_release: str = Field(description="Verified release of the writer.")
    record: str | None = Field(description="Sanitized pending record. NULL on refusal or after routing.", repr=False)
    reason: str | None = Field(description="Permanent refusal code. NULL on acceptance.")
    created_at: datetime = Field(description="Time the intake decision was made.")
    updated_at: datetime | None = Field(description="Last change time. NULL until an update.")
