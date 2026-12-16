"""Latest process health report without payloads."""

from datetime import datetime
from uuid import UUID

from maxitor_events.events_domain import EventsDomain
from pydantic import Field

from aoa.action_machine.domain import BaseCoreEntity
from aoa.action_machine.intents.entity import entity


@entity(description="Latest process health report without payloads.", domain=EventsDomain)
class EventWriterStatusCoreEntity(BaseCoreEntity):
    id: UUID = Field(description="Stable identity assigned before insertion.")
    writer_key: str = Field(description="Verified writer.")
    process_id: str = Field(description="Reporting process.")
    pending_bytes: int = Field(description="Pending canonical bytes.")
    oldest_pending_at: datetime | None = Field(description="Oldest pending time. NULL when empty.")
    write_error_at: datetime | None = Field(description="Last error time. NULL before failure.")
    limit_refused_at: datetime | None = Field(description="Last limit refusal. NULL until observed.")
    reported_at: datetime = Field(description="Time of the sample.")
    failures: int = Field(description="Total failed writes.")
    limit_refusals: int = Field(description="Total limit refusals.")
    refusals: int = Field(description="Total final refusals.")
    error: str | None = Field(description="Active safe transport error. NULL after recovery.")
    created_at: datetime = Field(description="Creation time of this record.")
    updated_at: datetime | None = Field(description="Last change time. NULL until the first update.")
