"""Shared fixed-duration allowance across processes of one writer."""

from datetime import datetime
from uuid import UUID

from maxitor_events.events_domain import EventsDomain
from pydantic import Field

from aoa.action_machine.domain import BaseCoreEntity
from aoa.action_machine.intents.entity import entity


@entity(description="Shared fixed-duration allowance across processes of one writer.", domain=EventsDomain)
class EventRateWindowCoreEntity(BaseCoreEntity):
    id: UUID = Field(description="Stable identity assigned before insertion.")
    writer_key: str = Field(description="Authenticated writer.")
    window_start: datetime = Field(description="Inclusive start of this allowance.")
    accepted_count: int = Field(description="Number of reserved new events.")
    created_at: datetime = Field(description="Creation time of this record.")
    updated_at: datetime | None = Field(description="Last change time. NULL until the first update.")
