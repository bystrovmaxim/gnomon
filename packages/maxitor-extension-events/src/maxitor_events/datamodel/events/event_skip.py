"""Compliance record for one skipped queue position."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from maxitor_events.datamodel.events.event_queue import EventQueueCoreEntity
from maxitor_events.events_domain import EventsDomain
from pydantic import Field

from aoa.action_machine.domain import AssociationOne, BaseCoreEntity, NoInverse
from aoa.action_machine.intents.entity import entity


@entity(description="Compliance record for one skipped queue position.", domain=EventsDomain)
class EventSkipCoreEntity(BaseCoreEntity):
    id: UUID = Field(description="Stable identity assigned before insertion.")
    event_queue: Annotated[AssociationOne[EventQueueCoreEntity], NoInverse()] = Field(
        description="Queue of the skipped event."
    )
    position: int = Field(description="Skipped position.")
    event_id: UUID = Field(description="Skipped event identity.")
    actor_id: UUID = Field(description="Administrator who skipped the event.")
    created_at: datetime = Field(description="Creation time of this record.")
    updated_at: datetime | None = Field(description="Last change time. NULL until the first update.")
