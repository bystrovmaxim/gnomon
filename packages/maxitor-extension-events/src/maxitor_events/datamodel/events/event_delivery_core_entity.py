"""One immutable projected event in a subscriber queue."""

from datetime import date, datetime
from typing import Annotated
from uuid import UUID

from maxitor_events.datamodel.events.channel_enum_entity import ChannelEnumEntity
from maxitor_events.datamodel.events.event_acceptance import EventAcceptanceCoreEntity
from maxitor_events.datamodel.events.event_queue import EventQueueCoreEntity
from maxitor_events.datamodel.events.level_enum_entity import LevelEnumEntity
from maxitor_events.datamodel.events.resolution_enum_entity import ResolutionEnumEntity
from maxitor_events.events_domain import EventsDomain
from pydantic import Field

from aoa.action_machine.domain import AssociationOne, BaseCoreEntity, NoInverse
from aoa.action_machine.intents.entity import entity


@entity(description="One immutable projected event in a subscriber queue.", domain=EventsDomain)
class EventDeliveryCoreEntity(BaseCoreEntity):
    id: UUID = Field(description="Stable identity assigned before insertion.")
    accepted_day: date = Field(description="UTC acceptance date and partition key.")
    event_acceptance: Annotated[AssociationOne[EventAcceptanceCoreEntity], NoInverse()] = Field(
        description="Permanent source acceptance."
    )
    event_queue: Annotated[AssociationOne[EventQueueCoreEntity], NoInverse()] = Field(description="Destination queue.")
    position: int = Field(description="Immutable position in that queue.")
    enabled_since: datetime = Field(description="Inclusive beginning of the eligible installation period.")
    writer_release: str = Field(description="Verified source release.")
    event_name: str = Field(description="Source event type.")
    channel: Annotated[AssociationOne[ChannelEnumEntity], NoInverse()] = Field(description="Original channel.")
    level: Annotated[AssociationOne[LevelEnumEntity], NoInverse()] = Field(description="Original severity.")
    written_at: datetime = Field(description="Time at the source.")
    receiver: str = Field(description="Reviewed receiver path.")
    envelope_kind: str = Field(description="Selected input contract.")
    body: str = Field(description="Sanitized immutable input for this subscriber.", repr=False)
    grant_generation: UUID | None = Field(description="Approval generation. NULL for ordinary delivery.")
    optional_period_id: UUID | None = Field(
        default=None, description="Optional coverage identity. NULL for required, core and journal copies."
    )
    attempt_id: UUID | None = Field(
        default=None, description="Outstanding dispatch identity. NULL when no attempt awaits settlement."
    )
    last_failed_delivery_at: datetime | None = Field(
        default=None, description="Time of a failed send. NULL without evidence of a send failure."
    )
    attempts: int = Field(description="Number of attempts.")
    next_attempt_at: datetime = Field(description="Earliest next attempt.")
    last_error_code: str | None = Field(description="Last failed attempt code. NULL before a failure.")
    resolved_at: datetime | None = Field(description="Resolution time. NULL while pending.")
    resolution: Annotated[AssociationOne[ResolutionEnumEntity] | None, NoInverse()] = Field(
        default=None, description="Disposition. NULL while pending."
    )
    created_at: datetime = Field(description="Creation time of this record.")
    updated_at: datetime | None = Field(description="Last change time. NULL until the first update.")
