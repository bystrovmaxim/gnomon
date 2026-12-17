"""One subscriber stream per organization."""

from datetime import datetime
from uuid import UUID

from maxitor_events.events_domain import EventsDomain
from pydantic import Field

from aoa.action_machine.domain import BaseCoreEntity
from aoa.action_machine.intents.entity import entity


@entity(description="One subscriber stream per organization.", domain=EventsDomain)
class EventQueueCoreEntity(BaseCoreEntity):
    id: UUID = Field(description="Stable identity assigned before insertion.")
    subscriber_key: str = Field(description="Subscriber passport identity.")
    organization_id: UUID = Field(description="Organization that owns this stream.")
    next_position: int = Field(description="Next unused position starting at one.")
    created_at: datetime = Field(description="Creation time of this record.")
    updated_at: datetime | None = Field(description="Last change time. NULL until the first update.")
