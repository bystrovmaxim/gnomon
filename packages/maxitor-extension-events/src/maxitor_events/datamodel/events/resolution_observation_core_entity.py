"""Counts of retained outcomes for one source in a subscriber queue."""

from typing import Annotated
from uuid import UUID

from maxitor_events.datamodel.events.event_queue import EventQueueCoreEntity
from maxitor_events.events_domain import EventsDomain
from pydantic import Field

from aoa.action_machine.domain import AssociationOne, BaseCoreEntity, NoInverse
from aoa.action_machine.intents.entity import entity


@entity(description="Retained delivery outcomes by queue and writer", domain=EventsDomain)
class ResolutionObservationCoreEntity(BaseCoreEntity):
    id: UUID = Field(description="An identity from the retained group")
    event_queue: Annotated[AssociationOne[EventQueueCoreEntity], NoInverse()] = Field(description="Destination queue")
    writer_key: str = Field(description="Verified writer of this group")
    delivered: int = Field(description="Positions with confirmed receipts")
    skipped: int = Field(description="Decisions by administrators")
    revoked: int = Field(description="Positions closed by selective revocation")
    ineligible: int = Field(description="Positions closed by installation or journal end")
