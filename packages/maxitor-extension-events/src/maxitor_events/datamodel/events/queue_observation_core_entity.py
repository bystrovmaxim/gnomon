"""One current queue and its first unresolved delivery."""

from typing import Annotated
from uuid import UUID

from maxitor_events.datamodel.events.event_delivery import EventDeliveryCoreEntity
from maxitor_events.events_domain import EventsDomain
from pydantic import Field

from aoa.action_machine.domain import AssociationOne, BaseCoreEntity, NoInverse
from aoa.action_machine.intents.entity import entity


@entity(description="Queue depth with its first outstanding delivery", domain=EventsDomain)
class QueueObservationCoreEntity(BaseCoreEntity):
    id: UUID = Field(description="Queue identity")
    depth: int = Field(description="Number of undelivered positions")
    head: Annotated[AssociationOne[EventDeliveryCoreEntity], NoInverse()] = Field(
        description="First unresolved position"
    )
