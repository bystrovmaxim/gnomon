"""Final content-free refusal of one event."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from maxitor_events.datamodel.events.reason_enum_entity import ReasonEnumEntity
from maxitor_events.events_domain import EventsDomain
from pydantic import Field

from aoa.action_machine.domain import AssociationOne, BaseCoreEntity, NoInverse
from aoa.action_machine.intents.entity import entity


@entity(description="Final content-free refusal of one event.", domain=EventsDomain)
class EventRefusalCoreEntity(BaseCoreEntity):
    id: UUID = Field(description="Stable identity assigned before insertion.")
    writer_key: str = Field(description="Authenticated writer.")
    event_id: UUID = Field(description="Original event identity.")
    reason: Annotated[AssociationOne[ReasonEnumEntity], NoInverse()] = Field(description="Stable refusal reason.")
    created_at: datetime = Field(description="Creation time of this record.")
    updated_at: datetime | None = Field(description="Last change time. NULL until the first update.")
