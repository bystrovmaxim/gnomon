"""Queue operations borrowed from the current event transaction."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, cast
from uuid import UUID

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
from maxitor_events.datamodel.events.resolution_observation_core_entity import ResolutionObservationCoreEntity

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
    ResolutionObservationCoreEntity,
)


@meta(description="Allocate and settle positions on the caller's private event transaction")
@entities(*EVENTS_ENTITIES)
class EventsStorageWrapper(SqlStorageWrapper):
    """Leave transaction and session ownership with the outer action."""

    @classmethod
    def get_wrapper_class(cls) -> type[EventsStorageWrapper]:
        return cls

    @property
    def _owner(self) -> EventsStorage | EventsStorageWrapper:
        return cast("EventsStorage | EventsStorageWrapper", self._connection_manager)

    async def append_positions(self, queues: list[EventQueueCoreEntity]) -> list[EventQueueHeadCoreEntity]:
        return await self._owner.append_positions(queues)

    async def unresolved(self, queue: EventQueueCoreEntity, position: int) -> list[EventDeliveryCoreEntity]:
        return await self._owner.unresolved(queue, position)

    async def retry(
        self, item: EventDeliveryCoreEntity, at: datetime, code: str, delay: int, *, failed_send: bool
    ) -> None:
        await self._owner.retry(item, at, code, delay, failed_send=failed_send)

    async def finish(self, item: EventDeliveryCoreEntity, at: datetime, reason: str) -> None:
        await self._owner.finish(item, at, reason)

    async def end_period(self, queue: UUID, since: datetime, grant: UUID | None, at: datetime) -> int:
        return await self._owner.end_period(queue, since, grant, at)

    async def revoke_periods(self, queue: UUID, periods: tuple[UUID, ...], at: datetime) -> int:
        return await self._owner.revoke_periods(queue, periods, at)

    async def advance(self, head: EventQueueHeadCoreEntity, at: datetime) -> None:
        await self._owner.advance(head, at)
