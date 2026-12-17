"""First unresolved delivery in a queue."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from maxitor_events.datamodel.events.event_queue import EventQueueCoreEntity
from maxitor_events.events_domain import EventsDomain
from pydantic import Field

from aoa.action_machine.domain import AssociationOne, BaseCoreEntity, NoInverse
from aoa.action_machine.intents.entity import entity


@entity(description="First unresolved delivery in a queue.", domain=EventsDomain)
class EventQueueHeadCoreEntity(BaseCoreEntity):
    id: UUID = Field(description="Stable identity assigned before insertion.")
    event_queue: Annotated[AssociationOne[EventQueueCoreEntity], NoInverse()] = Field(
        description="Queue with this head."
    )
    acknowledged_mark: int = Field(description="First unresolved position or next unused position.")
    created_at: datetime = Field(description="Creation time of this record.")
    updated_at: datetime | None = Field(description="Last change time. NULL until the first update.")
