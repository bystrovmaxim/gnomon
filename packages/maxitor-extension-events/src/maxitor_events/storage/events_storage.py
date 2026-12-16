"""Owned statements for the durable decisions, queue counters and projected deliveries."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta
from uuid import UUID, uuid4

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
from maxitor_events.datamodel.events.reason_enum_entity import ReasonEnumEntity
from maxitor_events.datamodel.events.resolution_enum_entity import ResolutionEnumEntity

from aoa.action_machine.domain import AssociationOne
from aoa.action_machine.intents.entities import entities
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.resources.postgres import PostgresStorage


@meta(description="PostgreSQL decisions, independent subscriber queues and writer limits")
@entities(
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
)
class EventsStorage(PostgresStorage):
    """Keep the append lock independent of the worker's acknowledgement lock."""

    @asynccontextmanager
    async def durable(self) -> AsyncIterator[None]:
        await self.begin()
        try:
            await self._execute("SET LOCAL synchronous_commit = on")
            yield
            await self.commit()
        except BaseException:
            await self.rollback()
            raise

    async def verify_ownership(self) -> None:
        """Reject missing tables or unexpected ownership even when the ledger is complete."""
        wrong = await self._fetchrow(
            """SELECT 1 FROM unnest($1::text[]) AS required(name)
               LEFT JOIN pg_class c ON c.oid=to_regclass(required.name)
               WHERE c.oid IS NULL OR c.relowner::regrole::text <> CASE
                 WHEN name='extension_migrations' THEN 'maxitor_installer' ELSE current_user::text END
               LIMIT 1""",
            (
                [
                    "extension_migrations",
                    "channel_codes",
                    "level_codes",
                    "reason_codes",
                    "resolution_codes",
                    "event_submissions",
                    "event_acceptances",
                    "event_refusals",
                    "event_queues",
                    "event_queue_heads",
                    "event_deliveries",
                    "event_skips",
                    "event_writer_statuses",
                    "event_rate_windows",
                ],
            ),
        )
        if wrong:
            raise ValueError("invalid event table ownership")

    async def prepare_day(self, day: date) -> None:
        """Identifiers and bounds come only from the host UTC calendar."""
        table = f"event_deliveries_{day:%Y%m%d}"
        if await self._fetchrow(
            "SELECT 1 FROM pg_inherits i JOIN pg_class c ON c.oid=i.inhrelid WHERE i.inhparent='event_deliveries'::regclass"
            " AND c.oid=to_regclass($1) AND c.relowner=current_user::regrole",
            (table,),
        ):
            return
        await self._execute("SELECT pg_advisory_xact_lock(hashtextextended('events:partitions', 0))")
        end = day + timedelta(days=1)
        await self._execute(
            f"CREATE TABLE IF NOT EXISTS {table} PARTITION OF event_deliveries FOR VALUES FROM ('{day}') TO ('{end}')"
        )
        if not await self._fetchrow(
            "SELECT 1 FROM pg_inherits i JOIN pg_class c ON c.oid=i.inhrelid WHERE i.inhparent='event_deliveries'::regclass"
            " AND c.oid=to_regclass($1) AND c.relowner=current_user::regrole",
            (table,),
        ):
            raise ValueError("invalid event partition")

    async def existing(self, ids: tuple[UUID, ...]) -> list[EventSubmissionCoreEntity]:
        rows = await self._fetch(
            "SELECT id, writer_key, writer_release, reason FROM event_submissions WHERE id=ANY($1::uuid[]) AND record IS NULL",
            (ids,),
        )
        return [EventSubmissionCoreEntity.partial(**row) for row in rows]

    async def pending(self) -> list[EventSubmissionCoreEntity]:
        rows = await self._fetch(
            "SELECT id, writer_key, writer_release, record FROM event_submissions WHERE record IS NOT NULL ORDER BY position LIMIT 100"
        )
        return [EventSubmissionCoreEntity.partial(**row) for row in rows]

    async def reserve(self, writer: str, now: datetime, count: int, maximum: int) -> EventRateWindowCoreEntity | None:
        """The conflict branch checks and increments under the same writer row lock."""
        row = await self._fetchrow(
            """
            INSERT INTO event_rate_windows AS w (id,writer_key,window_start,accepted_count,created_at)
            VALUES ($1,$2,$3,$4,$3)
            ON CONFLICT (writer_key) DO UPDATE SET
                window_start=CASE WHEN w.window_start <= $3 - interval '1 second' THEN $3 ELSE w.window_start END,
                accepted_count=CASE WHEN w.window_start <= $3 - interval '1 second' THEN $4 ELSE w.accepted_count+$4 END,
                updated_at=$3
            WHERE w.window_start <= $3 - interval '1 second' OR w.accepted_count <= $5 - $4
            RETURNING id,writer_key,window_start,accepted_count
            """,
            (uuid4(), writer, now, count, maximum),
        )
        return EventRateWindowCoreEntity.partial(**row) if row else None

    async def lock_submission(self, key: UUID) -> EventSubmissionCoreEntity | None:
        await self._execute("SELECT pg_advisory_xact_lock(hashtextextended($1, 0))", ("events:id:" + str(key),))
        row = await self._fetchrow(
            "SELECT id, writer_key, writer_release, record, reason FROM event_submissions WHERE id=$1",
            (key,),
        )
        return EventSubmissionCoreEntity.partial(**row) if row else None

    async def decide(self, item: EventSubmissionCoreEntity) -> None:
        await self._execute(
            "INSERT INTO event_submissions (id,writer_key,writer_release,reason,created_at)"
            " VALUES ($1,$2,$3,$4,$5) ON CONFLICT (id) DO UPDATE SET record=NULL,reason=$4,updated_at=$5"
            " WHERE event_submissions.record IS NOT NULL",
            (item.id, item.writer_key, item.writer_release, item.reason, item.created_at),
        )

    async def accept(self, item: EventAcceptanceCoreEntity) -> None:
        await self._execute(
            "INSERT INTO event_acceptances (id,writer_key,created_at) VALUES ($1,$2,$3)",
            (item.id, item.writer_key, item.created_at),
        )

    async def refuse(self, item: EventRefusalCoreEntity) -> None:
        await self._execute(
            "INSERT INTO event_refusals (id,writer_key,event_id,reason_code,created_at) VALUES ($1,$2,$3,$4,$5)"
            " ON CONFLICT (writer_key,event_id) DO NOTHING",
            (item.id, item.writer_key, item.event_id, item.reason.id, item.created_at),
        )

    async def append_position(self, item: EventQueueCoreEntity) -> EventQueueCoreEntity:
        row = await self._fetchrow(
            "INSERT INTO event_queues AS q (id,subscriber_key,organization_id,next_position,created_at)"
            " VALUES ($1,$2,$3,2,$4) ON CONFLICT (subscriber_key,organization_id) DO UPDATE"
            " SET next_position=q.next_position+1, updated_at=$4 RETURNING id,next_position",
            (item.id, item.subscriber_key, item.organization_id, item.created_at),
        )
        return EventQueueCoreEntity.partial(**row)

    async def head(self, queue: EventQueueCoreEntity, now: datetime) -> EventQueueHeadCoreEntity:
        await self._execute(
            "INSERT INTO event_queue_heads (id,event_queue_id,acknowledged_mark,created_at) VALUES ($1,$2,1,$3)"
            " ON CONFLICT (event_queue_id) DO NOTHING",
            (uuid4(), queue.id, now),
        )
        row = await self._fetchrow(
            "SELECT id, acknowledged_mark FROM event_queue_heads WHERE event_queue_id=$1", (queue.id,)
        )
        return EventQueueHeadCoreEntity.partial(**row, event_queue=AssociationOne(id=queue.id, entity=queue))

    async def enqueue(self, item: EventDeliveryCoreEntity) -> None:
        await self._execute(
            """INSERT INTO event_deliveries (
                id,accepted_day,event_acceptance_id,event_queue_id,position,enabled_since,
                writer_release,event_name,channel_code,level_code,written_at,receiver,envelope_kind,
                body,grant_generation,attempts,next_attempt_at,created_at
            ) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16,$17,$18)""",
            (
                item.id,
                item.accepted_day,
                item.event_acceptance.id,
                item.event_queue.id,
                item.position,
                item.enabled_since,
                item.writer_release,
                item.event_name,
                item.channel.id,
                item.level.id,
                item.written_at,
                item.receiver,
                item.envelope_kind,
                item.body,
                item.grant_generation,
                item.attempts,
                item.next_attempt_at,
                item.created_at,
            ),
        )
