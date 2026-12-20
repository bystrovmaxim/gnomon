"""Subscriber receipt and mark operations on the business connection."""

from uuid import UUID

from aoa.action_machine.intents.entities import entities
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.resources.postgres import PostgresStorage
from maxitor_plugin_sdk.events.event_receipt_mark_core_entity import EventReceiptMarkCoreEntity
from maxitor_plugin_sdk.events.handled_event_core_entity import HandledEventCoreEntity


@meta(description="Subscriber receipt and mark operations on the same connection as the effect")
@entities(EventReceiptMarkCoreEntity, HandledEventCoreEntity)
class HandledEventsStorage(PostgresStorage):
    """A plugin may bind these four methods to its own PostgresStorage."""

    async def lock_mark(self: PostgresStorage, organization: UUID) -> EventReceiptMarkCoreEntity:
        await self._execute(
            "INSERT INTO event_receipt_marks (organization_id,id,saved_mark,created_at) VALUES ($1,$1,1,now())"
            " ON CONFLICT (organization_id,id) DO NOTHING",
            (organization,),
        )
        row = await self._fetchrow(
            "SELECT id,organization_id,saved_mark,created_at,updated_at FROM event_receipt_marks WHERE organization_id=$1 AND id=$1 FOR UPDATE",
            (organization,),
        )
        return EventReceiptMarkCoreEntity(**row)

    async def advance(self: PostgresStorage, mark: EventReceiptMarkCoreEntity) -> None:
        await self._execute(
            "UPDATE event_receipt_marks SET saved_mark=$2,updated_at=now() WHERE organization_id=$1 AND id=$1",
            (mark.organization_id, mark.saved_mark),
        )
        await self._execute(
            "DELETE FROM handled_events WHERE organization_id=$1 AND queue_position<$2",
            (mark.organization_id, mark.saved_mark),
        )

    async def receipts(self: PostgresStorage, organization: UUID, key: UUID, position: int) -> list[HandledEventCoreEntity]:
        rows = await self._fetch(
            "SELECT id,organization_id,queue_position,created_at,updated_at FROM handled_events WHERE organization_id=$1 AND (id=$2 OR queue_position=$3)",
            (organization, key, position),
        )
        return [HandledEventCoreEntity(**row) for row in rows]

    async def claim(self: PostgresStorage, item: HandledEventCoreEntity) -> None:
        await self._execute(
            "INSERT INTO handled_events(organization_id,id,queue_position,created_at) VALUES ($1,$2,$3,now())",
            (item.organization_id, item.id, item.queue_position),
        )
