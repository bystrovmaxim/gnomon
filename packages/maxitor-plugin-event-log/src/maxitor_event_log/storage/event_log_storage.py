"""The only database resource of Event Log. All screen reads use version openings."""

from datetime import datetime
from uuid import UUID

from maxitor_plugin_sdk.core_functions import change_time_sql
from maxitor_plugin_sdk.events.event_receipt_mark_core_entity import EventReceiptMarkCoreEntity
from maxitor_plugin_sdk.events.handled_event_core_entity import HandledEventCoreEntity
from maxitor_plugin_sdk.events.handled_events_storage import HandledEventsStorage
from maxitor_plugin_sdk.moments import in_force

from aoa.action_machine.intents.entities import entities
from aoa.action_machine.intents.meta import meta
from maxitor_event_log.entities.event_log_entry import EventLogEntryCoreEntity

JOURNAL = "journal"
_COLUMNS = (
    "organization_id,id,queue_position,written_at,writer_key,event_name,channel_code,level_code,item_id,old_title,title"
)
_FROM = f"SELECT {_COLUMNS},valid_from_at AS created_at,updated_at FROM event_log_entries_versions v WHERE organization_id=$1"
_VISIBLE = " AND (($2::text IS NULL AND valid_to_at IS NULL) OR (" + in_force("v", "$2::text::timestamptz") + "))"


@meta(description="Journal results and receipts on one subscriber connection")
@entities(EventLogEntryCoreEntity, EventReceiptMarkCoreEntity, HandledEventCoreEntity)
class EventLogStorage(HandledEventsStorage):
    async def record(self, entry: EventLogEntryCoreEntity, operation: str) -> None:
        """The receipt lock is already held. Take the organization time inside this transaction."""
        opened = await self._fetchval(change_time_sql(("event_log_entries_versions",)), (str(entry.organization_id),))
        await self._execute(
            f"WITH saved AS (INSERT INTO event_log_entries ({_COLUMNS},created_at) "
            f"VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12) RETURNING {_COLUMNS},created_at) "
            f"INSERT INTO event_log_entries_versions ({_COLUMNS},created_at,valid_from_at,operation,author_id) "
            f"SELECT {_COLUMNS},created_at,created_at,$13,NULL FROM saved",
            (
                entry.organization_id,
                entry.id,
                entry.queue_position,
                entry.written_at,
                entry.writer_key,
                entry.event_name,
                entry.channel_code,
                entry.level_code,
                entry.item_id,
                entry.old_title,
                entry.title,
                opened,
                operation,
            ),
        )

    async def entries(
        self, organization: UUID, at: str | None, before: int | None, limit: int
    ) -> list[EventLogEntryCoreEntity]:
        rows = await self._fetch(
            _FROM + _VISIBLE + " AND ($3::bigint IS NULL OR queue_position<$3) ORDER BY queue_position DESC LIMIT $4",
            (organization, at, before, limit),
        )
        return [EventLogEntryCoreEntity(**row) for row in rows]

    async def openings(self, organization: UUID, start: str, end: str) -> list[EventLogEntryCoreEntity]:
        rows = await self._fetch(
            _FROM + " AND valid_from_at>$2 AND valid_from_at<=$3 ORDER BY valid_from_at,queue_position",
            (organization, datetime.fromisoformat(start), datetime.fromisoformat(end)),
        )
        return [EventLogEntryCoreEntity(**row) for row in rows]

    async def visible_entry(self, organization: UUID, at: str | None, key: UUID) -> EventLogEntryCoreEntity | None:
        row = await self._fetchrow(_FROM + _VISIBLE + " AND id=$3", (organization, at, key))
        return EventLogEntryCoreEntity(**row) if row else None
