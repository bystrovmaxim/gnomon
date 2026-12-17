"""One immutable, reviewed result in the organization journal."""

from datetime import UTC, datetime
from uuid import UUID

from maxitor_plugin_sdk.events.journal_event import JournalFields
from pydantic import Field

from aoa.action_machine.domain import BaseCoreEntity
from aoa.action_machine.intents.entity import entity
from maxitor_event_log.event_log_domain import EventLogDomain


@entity(description="An organization event as saved by the journal", domain=EventLogDomain)
class EventLogEntryCoreEntity(BaseCoreEntity):
    organization_id: UUID = Field(description="Organization of this receipt")
    id: UUID = Field(description="Original event UUID")
    queue_position: int = Field(description="Order of delivery in this organization")
    written_at: datetime = Field(description="Time at the writer")
    writer_key: str = Field(description="Original writer")
    event_name: str = Field(description="Original event name")
    channel_code: str = Field(description="Source channel")
    level_code: str = Field(description="Source level")
    fields: JournalFields | None = Field(description="Declared plugin fields, absent on metadata-only events")
    created_at: datetime = Field(description="Time the single version opened")
    updated_at: datetime | None = Field(description="Unused for immutable entries")

    @property
    def saved_at(self) -> str:
        return self.created_at.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")

    @property
    def source_time(self) -> str:
        return self.written_at.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")
