"""Subscriber receipt and mark operations on the business connection."""

from typing import cast
from uuid import UUID

from aoa.action_machine.intents.entities import entities
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.resources.postgres import PostgresStorage
from aoa.action_machine.resources.sql.sql_storage_wrapper import SqlStorageWrapper
from maxitor_plugin_sdk.events.event_receipt_mark_core_entity import EventReceiptMarkCoreEntity
from maxitor_plugin_sdk.events.handled_event_core_entity import HandledEventCoreEntity
from maxitor_plugin_sdk.installation_selection_core_entity import InstallationSelectionCoreEntity
from maxitor_plugin_sdk.installation_write_storage import InstallationWriteStorage, InstallationWriteStorageWrapper


@meta(description="Delivery receipts on the receiver action's transaction")
@entities(InstallationSelectionCoreEntity, EventReceiptMarkCoreEntity, HandledEventCoreEntity)
class HandledEventsStorageWrapper(SqlStorageWrapper):
    @classmethod
    def get_wrapper_class(cls) -> type["HandledEventsStorageWrapper"]:
        return cls

    lock_write_selection = InstallationWriteStorageWrapper.lock_write_selection

    async def lock_mark(self: SqlStorageWrapper, organization: UUID) -> EventReceiptMarkCoreEntity:
        return await cast("HandledEventsStorage", self._connection_manager).lock_mark(organization)

    async def advance(self: SqlStorageWrapper, mark: EventReceiptMarkCoreEntity) -> None:
        await cast("HandledEventsStorage", self._connection_manager).advance(mark)

    async def receipts(self: SqlStorageWrapper, organization: UUID, key: UUID, position: int) -> list[HandledEventCoreEntity]:
        return await cast("HandledEventsStorage", self._connection_manager).receipts(organization, key, position)

    async def claim(self: SqlStorageWrapper, item: HandledEventCoreEntity) -> None:
        await cast("HandledEventsStorage", self._connection_manager).claim(item)


@meta(description="Subscriber receipt and mark operations on the same connection as the effect")
@entities(InstallationSelectionCoreEntity, EventReceiptMarkCoreEntity, HandledEventCoreEntity)
class HandledEventsStorage(PostgresStorage):
    """Bind the receipt methods and installation selection to the subscriber's own PostgresStorage."""

    @classmethod
    def get_wrapper_class(cls) -> type[HandledEventsStorageWrapper]:
        return HandledEventsStorageWrapper

    lock_write_selection = InstallationWriteStorage.lock_write_selection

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
