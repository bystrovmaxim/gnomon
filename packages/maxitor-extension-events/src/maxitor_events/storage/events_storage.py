"""Owned statements for the durable decisions, queue counters and projected deliveries."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta
from uuid import UUID, uuid4
from weakref import WeakKeyDictionary

from maxitor.core.extension_api.delivery import DEPLOYMENT_LOCK, LIFECYCLE_LOCK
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

from aoa.action_machine.domain import AssociationOne
from aoa.action_machine.intents.entities import entities
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.resources.postgres import PostgresPool, PostgresStorage

# A new pool represents a new installation. Remember only successfully committed calendar checks.
_PREPARED: WeakKeyDictionary[PostgresPool, date] = WeakKeyDictionary()

_DECISION = """
    INSERT INTO event_submissions (id,writer_key,writer_release,reason,created_at)
    VALUES ($1,$2,$3,$4,$5)
    ON CONFLICT (id) DO UPDATE SET record=NULL,reason=excluded.reason,updated_at=excluded.created_at
    WHERE event_submissions.record IS NOT NULL
      AND event_submissions.writer_key=excluded.writer_key
      AND event_submissions.writer_release=excluded.writer_release
"""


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
    QueueObservationCoreEntity,
)
class EventsStorage(PostgresStorage):
    """Keep the append lock independent of the worker's acknowledgement lock."""

    @asynccontextmanager
    async def durable(self, *, prepare: date | None = None) -> AsyncIterator[None]:
        pool = self._pool
        refresh = prepare is not None and (pool is None or _PREPARED.get(pool) != prepare)
        await self.begin()
        try:
            await self._execute("SET LOCAL synchronous_commit = on")
            if refresh and prepare is not None:
                await self.prepare_day(prepare)
                await self.prepare_day(prepare + timedelta(days=1))
            yield
            await self.commit()
        except BaseException:
            # After failed writes, recheck both partitions on the next intake, including same-day retries.
            if pool is not None:
                _PREPARED.pop(pool, None)
            await self.rollback()
            raise
        if refresh and prepare is not None and pool is not None and not self.rollup:
            _PREPARED[pool] = prepare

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

    async def reserve(
        self, ids: tuple[UUID, ...], writer: str, now: datetime, maximum: int
    ) -> list[EventSubmissionCoreEntity] | None:
        """Return saved decisions, including an empty list on a new batch. No result means no allowance."""
        rows = await self._fetch(
            """
            WITH requested AS (SELECT DISTINCT unnest($1::uuid[]) AS id),
            saved AS (
                SELECT s.id,s.writer_key,s.writer_release,s.reason
                FROM event_submissions s JOIN requested USING(id) WHERE s.record IS NULL
            ), amount AS (
                SELECT count(*) AS n FROM requested r LEFT JOIN saved s USING(id) WHERE s.id IS NULL
            ), reserved AS (
                INSERT INTO event_rate_windows AS w (id,writer_key,window_start,accepted_count,created_at)
                SELECT $2,$3,$4,n,$4 FROM amount WHERE n BETWEEN 1 AND $5::bigint
                ON CONFLICT (writer_key) DO UPDATE SET
                    window_start=CASE WHEN w.window_start <= $4 - interval '1 second' THEN $4 ELSE w.window_start END,
                    accepted_count=CASE WHEN w.window_start <= $4 - interval '1 second' THEN excluded.accepted_count
                                        ELSE w.accepted_count+excluded.accepted_count END,
                    updated_at=$4
                WHERE w.window_start <= $4 - interval '1 second'
                   OR w.accepted_count <= $5 - excluded.accepted_count
                RETURNING id
            )
            SELECT s.id,s.writer_key,s.writer_release,s.reason FROM amount a LEFT JOIN saved s ON true
            WHERE a.n=0 OR EXISTS (SELECT FROM reserved)
            """,
            (ids, uuid4(), writer, now, maximum),
        )
        if not rows:
            return None
        return [EventSubmissionCoreEntity.partial(**row) for row in rows if row["id"] is not None]

    async def pending(self) -> list[EventSubmissionCoreEntity]:
        rows = await self._fetch(
            "SELECT id, writer_key, writer_release, record FROM event_submissions WHERE record IS NOT NULL ORDER BY position LIMIT 100"
        )
        return [EventSubmissionCoreEntity.partial(**row) for row in rows]

    async def lock_submission(self, key: UUID) -> EventSubmissionCoreEntity | None:
        await self._execute("SELECT pg_advisory_xact_lock(hashtextextended($1, 0))", ("events:id:" + str(key),))
        row = await self._fetchrow(
            "SELECT id, writer_key, writer_release, record, reason FROM event_submissions WHERE id=$1",
            (key,),
        )
        return EventSubmissionCoreEntity.partial(**row) if row else None

    async def decide(self, item: EventSubmissionCoreEntity) -> None:
        await self._execute(_DECISION, (item.id, item.writer_key, item.writer_release, item.reason, item.created_at))

    async def accept(self, item: EventSubmissionCoreEntity) -> EventAcceptanceCoreEntity:
        """Keep the locked decision and the permanent acceptance identity in the same write."""
        row = await self._fetchrow(
            "WITH decision AS ("
            + _DECISION
            + """ RETURNING id,writer_key)
            INSERT INTO event_acceptances (id,writer_key,created_at)
            SELECT id,writer_key,$5 FROM decision
            RETURNING id,writer_key,created_at,updated_at""",
            (item.id, item.writer_key, item.writer_release, item.reason, item.created_at),
        )
        if not row:
            raise ValueError("event decision changed during acceptance")
        return EventAcceptanceCoreEntity.partial(**row)

    async def refuse(self, item: EventRefusalCoreEntity) -> None:
        await self._execute(
            "INSERT INTO event_refusals (id,writer_key,event_id,reason_code,created_at) VALUES ($1,$2,$3,$4,$5)"
            " ON CONFLICT (writer_key,event_id) DO NOTHING",
            (item.id, item.writer_key, item.event_id, item.reason.id, item.created_at),
        )

    async def append_positions(self, queues: list[EventQueueCoreEntity]) -> list[EventQueueHeadCoreEntity]:
        """Reserve in the caller's lock order. Read the marks with a fresh snapshot after any conflicting insert."""
        if not queues:
            return []
        assigned = await self._fetch(
            """WITH assigned AS (
                   INSERT INTO event_queues AS q (id,subscriber_key,organization_id,next_position,created_at)
                   SELECT id,subscriber,organization,2,created FROM
                     unnest($1::uuid[], $2::text[], $3::uuid[], $4::timestamptz[])
                     WITH ORDINALITY AS batch(id,subscriber,organization,created,ordinal)
                   ORDER BY ordinal
                   ON CONFLICT (subscriber_key,organization_id) DO UPDATE
                     SET next_position=q.next_position+1,updated_at=excluded.created_at
                   RETURNING id,subscriber_key,organization_id,next_position,created_at
               ), opened AS (
                   INSERT INTO event_queue_heads (id,event_queue_id,acknowledged_mark,created_at)
                   SELECT gen_random_uuid(),id,1,created_at FROM assigned WHERE next_position=2
                   ON CONFLICT (event_queue_id) DO NOTHING
               )
               SELECT id,subscriber_key,organization_id,next_position FROM assigned""",
            (
                [q.id for q in queues],
                [q.subscriber_key for q in queues],
                [q.organization_id for q in queues],
                [q.created_at for q in queues],
            ),
        )
        by_id = {r["id"]: EventQueueCoreEntity.partial(**r) for r in assigned}
        marks = await self._fetch(
            "SELECT id,event_queue_id,acknowledged_mark FROM event_queue_heads WHERE event_queue_id=ANY($1::uuid[])",
            (list(by_id),),
        )
        heads = {}
        for row in marks:
            queue = by_id[row["event_queue_id"]]
            heads[queue.organization_id, queue.subscriber_key] = EventQueueHeadCoreEntity.partial(
                id=row["id"],
                event_queue=AssociationOne(id=queue.id, entity=queue),
                acknowledged_mark=row["acknowledged_mark"],
            )
        if len(heads) != len(queues):
            raise ValueError("missing event queue head")
        return [heads[q.organization_id, q.subscriber_key] for q in queues]

    async def enqueue(self, items: list[EventDeliveryCoreEntity]) -> None:
        """Insert all authorized copies in one call with a fixed parameter count."""
        if not items:
            return
        await self._execute(
            """INSERT INTO event_deliveries (
                id,accepted_day,event_acceptance_id,event_queue_id,position,enabled_since,
                writer_release,event_name,channel_code,level_code,written_at,receiver,envelope_kind,
                body,grant_generation,attempts,next_attempt_at,created_at
            ) SELECT id,day,acceptance,queue,pos,since,release,name,channel,level,written,receiver,kind,
                     body,grant_id,attempts,next_attempt,created
                FROM unnest($1::uuid[], $2::date[], $3::uuid[], $4::uuid[], $5::bigint[], $6::timestamptz[],
                            $7::text[], $8::text[], $9::text[], $10::text[], $11::timestamptz[], $12::text[],
                            $13::text[], $14::text[], $15::uuid[], $16::bigint[], $17::timestamptz[], $18::timestamptz[])
                  AS batch(id,day,acceptance,queue,pos,since,release,name,channel,level,written,receiver,kind,
                           body,grant_id,attempts,next_attempt,created)""",
            (
                [item.id for item in items],
                [item.accepted_day for item in items],
                [item.event_acceptance.id for item in items],
                [item.event_queue.id for item in items],
                [item.position for item in items],
                [item.enabled_since for item in items],
                [item.writer_release for item in items],
                [item.event_name for item in items],
                [item.channel.id for item in items],
                [item.level.id for item in items],
                [item.written_at for item in items],
                [item.receiver for item in items],
                [item.envelope_kind for item in items],
                [item.body for item in items],
                [item.grant_generation for item in items],
                [item.attempts for item in items],
                [item.next_attempt_at for item in items],
                [item.created_at for item in items],
            ),
        )

    async def due(self, now: datetime) -> list[EventQueueCoreEntity]:
        rows = await self._fetch(
            """SELECT q.id,q.organization_id,q.subscriber_key FROM event_queues q
               JOIN event_queue_heads h ON h.event_queue_id=q.id
               JOIN event_deliveries d ON d.event_queue_id=q.id AND d.position=h.acknowledged_mark
               WHERE d.resolved_at IS NULL AND d.next_attempt_at <= $1
               ORDER BY d.next_attempt_at,q.id""",
            (now,),
        )
        return [EventQueueCoreEntity.partial(**row) for row in rows]

    async def find_queue(self, org: UUID, subscriber: str) -> EventQueueCoreEntity | None:
        row = await self._fetchrow(
            "SELECT id,organization_id,subscriber_key,next_position,created_at,updated_at FROM event_queues WHERE organization_id=$1 AND subscriber_key=$2",
            (org, subscriber),
        )
        return EventQueueCoreEntity(**row) if row else None

    async def lock_head(self, queue: EventQueueCoreEntity, *, worker: bool = False) -> EventQueueHeadCoreEntity | None:
        if worker:
            # CASE preserves deployment-before-organization lock order without another round trip.
            acquired = await self._fetchval(
                """SELECT CASE WHEN pg_try_advisory_xact_lock_shared($1,$2)
                          THEN pg_try_advisory_xact_lock_shared($3,hashtext($4::text::uuid::text))
                          ELSE false END""",
                (*DEPLOYMENT_LOCK, LIFECYCLE_LOCK, str(queue.organization_id)),
            )
            if not acquired:
                return None
        sql = "SELECT id,acknowledged_mark FROM event_queue_heads WHERE event_queue_id=$1 FOR UPDATE"
        row = await self._fetchrow(sql + (" SKIP LOCKED" if worker else ""), (queue.id,))
        if not row:
            return None
        return EventQueueHeadCoreEntity.partial(**row, event_queue=AssociationOne(id=queue.id, entity=queue))

    async def unresolved(
        self, queue: EventQueueCoreEntity, position: int | None = None
    ) -> list[EventDeliveryCoreEntity]:
        rows = await self._fetch(
            """SELECT d.id,d.accepted_day,d.position,d.enabled_since,d.event_name,d.channel_code,d.level_code,
                      d.written_at,d.envelope_kind,d.body,d.grant_generation,d.attempts,d.next_attempt_at,
                      d.event_acceptance_id,a.writer_key,d.receiver
               FROM event_deliveries d JOIN event_acceptances a ON a.id=d.event_acceptance_id
               WHERE d.event_queue_id=$1 AND d.resolved_at IS NULL AND ($2::bigint IS NULL OR d.position=$2)
               ORDER BY d.position""",
            (queue.id, position),
        )
        result = []
        for row in rows:
            values = dict(row)
            acceptance = EventAcceptanceCoreEntity.partial(
                id=values.pop("event_acceptance_id"), writer_key=values.pop("writer_key")
            )
            result.append(
                EventDeliveryCoreEntity.partial(
                    channel=AssociationOne(id=values.pop("channel_code")),
                    level=AssociationOne(id=values.pop("level_code")),
                    event_acceptance=AssociationOne(id=acceptance.id, entity=acceptance),
                    event_queue=AssociationOne(id=queue.id, entity=queue),
                    **values,
                )
            )
        return result

    async def retry(self, item: EventDeliveryCoreEntity, at: datetime, code: str, delay: int) -> None:
        await self._execute(
            """UPDATE event_deliveries SET attempts=attempts+1,updated_at=$3,last_error_code=$4,next_attempt_at=$5
               WHERE id=$1 AND accepted_day=$2 AND resolved_at IS NULL""",
            (item.id, item.accepted_day, at, code, at + timedelta(seconds=delay)),
        )

    async def finish(self, item: EventDeliveryCoreEntity, at: datetime, reason: str) -> None:
        changed = await self._execute(
            """UPDATE event_deliveries SET resolved_at=$3,resolution_code=$4,updated_at=$3,
                   attempts=attempts+CASE WHEN $4='delivered' THEN 1 ELSE 0 END
               WHERE id=$1 AND accepted_day=$2 AND resolved_at IS NULL AND event_queue_id=$5 AND position=$6""",
            (item.id, item.accepted_day, at, reason, item.event_queue.id, item.position),
        )
        if changed != "UPDATE 1":
            raise ValueError("lost delivery claim")

    async def end_period(self, queue: UUID, since: datetime, grant: UUID | None, at: datetime) -> int:
        result = await self._execute(
            """UPDATE event_deliveries SET resolved_at=$4,resolution_code='ineligible',updated_at=$4
               WHERE event_queue_id=$1 AND enabled_since=$2 AND grant_generation IS NOT DISTINCT FROM $3::uuid
                 AND resolved_at IS NULL""",
            (queue, since, grant, at),
        )
        return int(result.split()[-1])

    async def advance(self, head: EventQueueHeadCoreEntity, at: datetime) -> None:
        changed = await self._execute(
            """UPDATE event_queue_heads AS h SET updated_at=$3,acknowledged_mark=coalesce(
                   (SELECT min(position) FROM event_deliveries d WHERE d.event_queue_id=q.id AND d.resolved_at IS NULL),
                   q.next_position)
               FROM event_queues q WHERE h.event_queue_id=q.id AND h.id=$1 AND h.acknowledged_mark=$2""",
            (head.id, head.acknowledged_mark, at),
        )
        if changed != "UPDATE 1":
            raise ValueError("stale event head")

    async def skipped(self, queue: UUID, position: int) -> EventSkipCoreEntity | None:
        row = await self._fetchrow(
            "SELECT id,event_id,actor_id,created_at FROM event_skips WHERE event_queue_id=$1 AND position=$2",
            (queue, position),
        )
        return (
            EventSkipCoreEntity.partial(**row, position=position, event_queue=AssociationOne(id=queue)) if row else None
        )

    async def save_skip(self, fact: EventSkipCoreEntity) -> None:
        await self._execute(
            """INSERT INTO event_skips(id,event_queue_id,position,event_id,actor_id,created_at)
               VALUES ($1,$2,$3,$4,$5,$6)""",
            (fact.id, fact.event_queue.id, fact.position, fact.event_id, fact.actor_id, fact.created_at),
        )

    async def cleanup(self, today: date, keep: int) -> int:
        await self._execute("SELECT pg_advisory_xact_lock(hashtextextended('events:partitions', 0))")
        partitions = await self._fetch(
            """SELECT c.relname FROM pg_inherits i JOIN pg_class c ON c.oid=i.inhrelid
               WHERE i.inhparent='event_deliveries'::regclass AND c.relname ~ '^event_deliveries_[0-9]{8}$'
               ORDER BY c.relname"""
        )
        removed = 0
        for row in partitions:
            day = datetime.strptime(row["relname"], "event_deliveries_%Y%m%d").date()
            if day >= today:
                continue
            table = f"event_deliveries_{day:%Y%m%d}"
            await self._execute(f"LOCK TABLE {table} IN ACCESS EXCLUSIVE MODE")
            retained = await self._fetchval(
                f"SELECT EXISTS(SELECT 1 FROM {table} WHERE resolved_at IS NULL OR (resolved_at AT TIME ZONE 'UTC')::date >= $1)",
                (today - timedelta(days=min(keep, today.toordinal() - 1)),),
            )
            if not retained:
                await self._execute(f"DROP TABLE {table}")
                removed += 1
        return removed

    async def record_health(self, sample: EventWriterStatusCoreEntity) -> None:
        await self._execute(
            """INSERT INTO event_writer_statuses
               (id,writer_key,process_id,pending_bytes,oldest_pending_at,write_error_at,limit_refused_at,
                reported_at,failures,limit_refusals,refusals,error,created_at)
               VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$8)
               ON CONFLICT (writer_key,process_id) DO UPDATE SET
               pending_bytes=excluded.pending_bytes,oldest_pending_at=excluded.oldest_pending_at,
               write_error_at=coalesce(excluded.write_error_at,event_writer_statuses.write_error_at),
               limit_refused_at=coalesce(excluded.limit_refused_at,event_writer_statuses.limit_refused_at),
               reported_at=excluded.reported_at,failures=excluded.failures,limit_refusals=excluded.limit_refusals,
               refusals=excluded.refusals,error=excluded.error,updated_at=excluded.reported_at
               WHERE excluded.reported_at>=event_writer_statuses.reported_at""",
            (
                sample.id,
                sample.writer_key,
                sample.process_id,
                sample.pending_bytes,
                sample.oldest_pending_at,
                sample.write_error_at,
                sample.limit_refused_at,
                sample.reported_at,
                sample.failures,
                sample.limit_refusals,
                sample.refusals,
                sample.error,
            ),
        )

    async def recent_refusals(self) -> list[EventRefusalCoreEntity]:
        """The operator sees only the latest fifty identities and stable codes."""
        rows = await self._fetch(
            "SELECT id, writer_key, event_id, reason_code, created_at FROM event_refusals "
            "ORDER BY created_at DESC, id DESC LIMIT 50",
            (),
        )
        return [
            EventRefusalCoreEntity.partial(
                id=row["id"],
                writer_key=row["writer_key"],
                event_id=row["event_id"],
                reason=AssociationOne(id=row["reason_code"]),
                created_at=row["created_at"],
            )
            for row in rows
        ]

    async def process_observations(self) -> list[EventWriterStatusCoreEntity]:
        rows = await self._fetch(
            """SELECT id,writer_key,process_id,pending_bytes,oldest_pending_at,write_error_at,
               limit_refused_at,reported_at,failures,limit_refusals,refusals,error,created_at,updated_at
               FROM event_writer_statuses ORDER BY writer_key,process_id""",
            (),
        )
        return [EventWriterStatusCoreEntity(**row) for row in rows]

    async def queue_observations(self, organization: UUID | None) -> list[QueueObservationCoreEntity]:
        rows = await self._fetch(
            """SELECT q.id,q.organization_id,q.subscriber_key,d.id AS head_id,d.event_acceptance_id,
                d.position,d.event_name,d.attempts,d.next_attempt_at,d.last_error_code,d.created_at,
                (SELECT count(*) FROM event_deliveries n
                 WHERE n.event_queue_id=q.id AND n.resolved_at IS NULL) AS depth
            FROM event_queues q JOIN event_queue_heads h ON h.event_queue_id=q.id
            JOIN event_deliveries d ON d.event_queue_id=q.id AND d.position=h.acknowledged_mark
            WHERE d.resolved_at IS NULL AND ($1::uuid IS NULL OR q.organization_id=$1)
            ORDER BY q.organization_id,q.subscriber_key""",
            (organization,),
        )
        result = []
        for row in rows:
            queue = EventQueueCoreEntity.partial(
                id=row["id"], organization_id=row["organization_id"], subscriber_key=row["subscriber_key"]
            )
            delivery = EventDeliveryCoreEntity.partial(
                id=row["head_id"],
                position=row["position"],
                event_queue=AssociationOne(id=queue.id, entity=queue),
                event_acceptance=AssociationOne(id=row["event_acceptance_id"]),
                event_name=row["event_name"],
                attempts=row["attempts"],
                next_attempt_at=row["next_attempt_at"],
                last_error_code=row["last_error_code"],
                created_at=row["created_at"],
            )
            result.append(
                QueueObservationCoreEntity(
                    id=queue.id, depth=row["depth"], head=AssociationOne(id=delivery.id, entity=delivery)
                )
            )
        return result
