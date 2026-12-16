"""Permanent acceptance identity for a routed event."""

from datetime import datetime
from uuid import UUID

from maxitor_events.events_domain import EventsDomain
from pydantic import Field

from aoa.action_machine.domain import BaseCoreEntity
from aoa.action_machine.intents.entity import entity


@entity(description="Permanent acceptance identity for a routed event.", domain=EventsDomain)
class EventAcceptanceCoreEntity(BaseCoreEntity):
    id: UUID = Field(description="Stable identity assigned before insertion.")
    writer_key: str = Field(description="Authenticated writer.")
    created_at: datetime = Field(description="Creation time of this record.")
    updated_at: datetime | None = Field(description="Last change time. NULL until the first update.")
