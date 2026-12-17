"""Public list projection of a saved event."""

from uuid import UUID

from maxitor_plugin_sdk.events.journal_event import JournalFields
from pydantic import BaseModel

from maxitor_event_log.entities.event_log_entry import EventLogEntryCoreEntity


class EntrySchema(BaseModel):
    id: UUID
    position: int
    written_at: str
    saved_at: str
    writer: str
    event: str
    channel: str
    level: str
    fields: JournalFields | None

    @classmethod
    def of(cls, row: EventLogEntryCoreEntity) -> "EntrySchema":
        return cls(
            id=row.id,
            position=row.queue_position,
            written_at=row.source_time,
            saved_at=row.saved_at,
            writer=row.writer_key,
            event=row.event_name,
            channel=row.channel_code,
            level=row.level_code,
            fields=row.fields,
        )
