"""Queue operations borrowed from the current event transaction."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from maxitor_events.datamodel.events.channel_enum_entity import ChannelEnumEntity
from maxitor_events.datamodel.events.event_acceptance import EventAcceptanceCoreEntity
from maxitor_events.datamodel.events.event_delivery import EventDeliveryCoreEntity
from maxitor_events.datamodel.events.event_queue import EventQueueCoreEntity
from maxitor_events.datamodel.events.event_queue_head import EventQueueHeadCoreEntity
from maxitor_events.datamodel.events.event_rate_window import EventRateWindowCoreEntity
from maxitor_events.datamodel.events.event_refusal import EventRefusalCoreEntity
from maxitor_events.datamodel.events.event_skip import EventSkipCoreEntity
from maxitor_events.datamodel.events.event_submission import EventSubmissionCoreEntity
from maxitor_events.datamodel.events.event_writer_status import EventWriterStatusCoreEntity
from maxitor_events.datamodel.events.level_enum_entity import LevelEnumEntity
from maxitor_events.datamodel.events.queue_observation_core_entity import QueueObservationCoreEntity
from maxitor_events.datamodel.events.reason_enum_entity import ReasonEnumEntity
from maxitor_events.datamodel.events.resolution_enum_entity import ResolutionEnumEntity

from aoa.action_machine.intents.entities import entities
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.resources.sql.sql_storage_wrapper import SqlStorageWrapper

if TYPE_CHECKING:
    from maxitor_events.storage.events_storage import EventsStorage

EVENTS_ENTITIES = (
    ChannelEnumEntity,
    LevelEnumEntity,
    ReasonEnumEntity,
    ResolutionEnumEntity,
    EventSubmissionCoreEntity,
    EventAcceptanceCoreEntity,
    EventRefusalCoreEntity,
    EventRateWindowCoreEntity,
    EventQueueCoreEntity,
    EventQueueHeadCoreEntity,
    EventDeliveryCoreEntity,
    EventSkipCoreEntity,
    EventWriterStatusCoreEntity,
    QueueObservationCoreEntity,
)


@meta(description="Allocate positions on the caller's private event transaction")
@entities(*EVENTS_ENTITIES)
class EventsStorageWrapper(SqlStorageWrapper):
    """Only the intake or skip action can commit its pending positions."""

    @classmethod
    def get_wrapper_class(cls) -> type[EventsStorageWrapper]:
        return cls

    async def append_positions(self, queues: list[EventQueueCoreEntity]) -> list[EventQueueHeadCoreEntity]:
        caller = cast("EventsStorage | EventsStorageWrapper", self._connection_manager)
        return await caller.append_positions(queues)
