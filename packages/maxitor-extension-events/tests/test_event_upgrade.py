"""Preserve staged submissions, pending queues and the committed ledger through upgrades."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import asyncpg
import pytest
from events_host import ORG, VERSION, WRITER, service
from fixtures_events import observer
from maxitor.core.extensions.migrate import Script, apply_pending
from maxitor.core.storage.extension_migrations_storage import ExtensionMigrationsStorage
from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID

from aoa.action_machine.resources.postgres import PostgresPool


@pytest.mark.parametrize("database", ["existing_queues"], indirect=True)
async def test_populated_queues_survive_a_failed_upgrade_and_restart(database):
    files = sorted((database["package"] / "migrations").glob("*.sql"))
    old = tuple(Script.read("events", file.name, file.read_bytes()) for file in files[:3])
    async with PostgresPool(database["ext_events"], min_size=1, max_size=2) as pool:
        ledger = ExtensionMigrationsStorage(pool=pool)
        await ledger.open()
        try:
            await apply_pending(ledger, "events", "1.4.0", old, 0)
        finally:
            await ledger.close()

    db = await asyncpg.connect(database["ext_events"])
    try:
        today = datetime.now(UTC).date()
        day = today - timedelta(days=7)
        end = day + timedelta(days=1)
        failed = datetime.combine(day, datetime.min.time(), UTC) + timedelta(hours=2)
        await db.execute(
            f"CREATE TABLE event_deliveries_{day:%Y%m%d} PARTITION OF event_deliveries "
            f"FOR VALUES FROM ('{day}') TO ('{end}')"
        )
        errors = ["timeout", "invalid_receipt", "receiver_unavailable", "offline", "incompatible", "unavailable", None]
        for index, error in enumerate(errors):
            event, queue = uuid4(), uuid4()
            journal = index == 1
            await db.execute(
                "INSERT INTO event_submissions (id,writer_key,writer_release,created_at) VALUES ($1,$2,$3,$4)",
                event,
                WRITER,
                VERSION,
                failed,
            )
            await db.execute("INSERT INTO event_acceptances VALUES ($1,$2,$3,NULL)", event, WRITER, failed)
            await db.execute(
                "INSERT INTO event_queues VALUES ($1,$2,$3,42,$4,NULL)",
                queue,
                JOURNAL_ID if journal else f"io.test.observer{index}",
                ORG,
                failed,
            )
            await db.execute("INSERT INTO event_queue_heads VALUES ($1,$2,41,$3,NULL)", uuid4(), queue, failed)
            await db.execute(
                """INSERT INTO event_deliveries (
                       id,accepted_day,event_acceptance_id,event_queue_id,position,enabled_since,writer_release,
                       event_name,channel_code,level_code,written_at,receiver,envelope_kind,body,grant_generation,
                       attempts,next_attempt_at,last_error_code,created_at,updated_at
                   ) VALUES ($1,$2,$3,$4,41,$5,$6,'InvoiceCreated','business','info',$5,'/events/input',
                             $7,$8,$9,$10,$5,$11,$5,$12)""",
                uuid4(),
                day,
                event,
                queue,
                failed,
                VERSION,
                "journal" if journal else "named",
                '{"position":41,"acknowledged_mark":41}',
                uuid4() if journal else None,
                int(error is not None),
                error,
                failed if error else None,
            )
        history = "SELECT id,ordinal,name,sha256,release_version,created_at FROM extension_migrations ORDER BY ordinal"
        rows = """SELECT d.id,d.accepted_day,d.event_acceptance_id,d.event_queue_id,d.position,d.enabled_since,
                         d.writer_release,d.envelope_kind,d.body,d.grant_generation,d.attempts,d.last_error_code,
                         d.next_attempt_at,d.updated_at,d.resolved_at,q.next_position,h.acknowledged_mark
                  FROM event_deliveries d JOIN event_queues q ON q.id=d.event_queue_id
                  JOIN event_queue_heads h ON h.event_queue_id=q.id ORDER BY d.id"""
        before = await db.fetch(rows)
        prefix = await db.fetch(history)
        assert len(before) == len(errors) and len(prefix) == 3
        # Interrupt the new file after the columns and checks have been added.
        await db.execute("CREATE INDEX event_pending_periods ON event_queues(id)")
        with pytest.raises(ValueError, match=r"migration 0004_optional_event_periods\.sql failed"):
            async with service(database):
                pytest.fail("incomplete upgrade reached readiness")
        assert await db.fetch(history) == prefix
        assert await db.fetch(rows) == before
        assert not await db.fetchval("SELECT 1 FROM resolution_codes WHERE code='revoked'")
        assert not await db.fetchval(
            "SELECT 1 FROM pg_attribute WHERE attrelid='event_deliveries'::regclass AND attname='attempt_id'"
        )
        await db.execute("DROP INDEX event_pending_periods")

        for _ in range(2):
            async with service(database):
                records = await db.fetch(history)
                assert records[:-1] == prefix and records[-1]["release_version"] == "1.5.0"
                assert await db.fetch(rows) == before
                assert (
                    await db.fetchval("SELECT display_name FROM resolution_codes WHERE code='revoked'")
                    == "Access revoked"
                )
                assert not await db.fetchval(
                    "SELECT 1 FROM event_deliveries WHERE optional_period_id IS NOT NULL OR attempt_id IS NOT NULL"
                )
                evidence = await db.fetch(
                    "SELECT last_error_code,last_failed_delivery_at FROM event_deliveries WHERE resolved_at IS NULL"
                )
                assert dict(evidence) == {error: failed if error in errors[:3] else None for error in errors}

        tables = [
            "event_deliveries",
            *(f"event_deliveries_{date:%Y%m%d}" for date in (day, today, today + timedelta(days=1))),
        ]
        for table in tables:
            checks = await db.fetch(
                "SELECT conname FROM pg_constraint WHERE conrelid=$1::text::regclass AND contype='c'", table
            )
            assert {"delivery_scope", "delivery_revocation", "delivery_attempt", "delivery_resolution"} <= {
                row["conname"] for row in checks
            }
            assert await db.fetchval(
                """SELECT 1 FROM pg_index WHERE indrelid=$1::text::regclass AND indisvalid
                   AND replace(pg_get_indexdef(indexrelid), '"', '') LIKE '%(event_queue_id, optional_period_id, position) WHERE %'""",
                table,
            )
        for change, constraint in (
            ("optional_period_id=gen_random_uuid() WHERE grant_generation IS NOT NULL", "delivery_scope"),
            ("resolution_code='revoked',resolved_at=now()", "delivery_revocation"),
            ("resolution_code='delivered',resolved_at=now(),attempt_id=gen_random_uuid()", "delivery_attempt"),
        ):
            with pytest.raises(asyncpg.CheckViolationError, match=constraint):
                await db.execute(f"UPDATE event_deliveries SET {change}")
        await db.execute(
            """UPDATE event_deliveries SET optional_period_id=$1,resolution_code='revoked',resolved_at=now()
               WHERE last_error_code='timeout'""",
            uuid4(),
        )
        assert await db.fetchval("SELECT count(*) FROM event_deliveries WHERE resolution_code='revoked'") == 1
    finally:
        await db.close()


@pytest.mark.parametrize("database", ["upgrade"], indirect=True)
async def test_committed_submissions_are_processed_once_before_readiness(database):
    rows = database["staged"]
    db = await observer(database)
    try:
        assert await db.fetchval("SELECT count(*) FROM event_submissions WHERE record IS NOT NULL") == 0
        assert await db.fetchval("SELECT count(*) FROM event_acceptances") == 2
        assert await db.fetchval("SELECT count(*) FROM event_refusals WHERE reason_code='unknown_organization'") == 1
        async with service(database) as client:
            assert (await client.submit(rows)).status_code == 200
        assert await db.fetchval("SELECT count(*) FROM event_acceptances") == 2
        assert await db.fetchval("SELECT count(*) FROM event_deliveries") == 0
        versions = await db.fetch("SELECT release_version FROM extension_migrations ORDER BY ordinal")
        assert [row[0] for row in versions] == ["1.0.0", "1.5.0", "1.5.0", "1.5.0"]
        today = datetime.now(UTC).date()
        for day in (today, today + timedelta(days=1)):
            table = f"event_deliveries_{day:%Y%m%d}"
            assert (
                await db.fetchval("SELECT relowner::regrole::text FROM pg_class WHERE relname=$1", table)
                == "ext_events"
            )
            assert not await db.fetchval("SELECT has_table_privilege('app',$1,'SELECT')", table)
        assert (
            await db.fetchval("SELECT relowner::regrole::text FROM pg_class WHERE relname='extension_migrations'")
            == "maxitor_installer"
        )
        assert not await db.fetchval("SELECT has_table_privilege('ext_events','app.event_service_keys','SELECT')")
        assert not await db.fetchval("SELECT has_table_privilege('app','ext_events.event_queues','UPDATE')")
    finally:
        await db.close()


@pytest.mark.parametrize(
    ("setting", "bad"),
    [
        ("MAXITOR_EVENTS_KEEP_DELIVERED_DAYS", "-1"),
        ("MAXITOR_EVENTS_MAX_PER_SECOND", "0"),
        ("MAXITOR_EVENTS_MAX_BATCH", "101"),
        ("MAXITOR_EVENTS_PENDING_ALERT_BYTES", "8388608"),
        ("MAXITOR_EVENTS_QUEUE_ALERT_DEPTH", "2.5"),
    ],
)
async def test_invalid_profiles_never_activate(database, setting, bad):
    with pytest.raises(ValueError, match="binding failed"):
        async with service(database, **{setting: bad}):
            pytest.fail("invalid profile became available")


async def test_a_complete_ledger_never_masks_the_wrong_table_owner(database):
    db = await observer(database)
    try:
        await db.execute("ALTER TABLE event_skips OWNER TO maxitor_installer")
        with pytest.raises(ValueError, match="binding failed"):
            async with service(database):
                pytest.fail("wrong table owner reached readiness")
    finally:
        await db.execute("ALTER TABLE event_skips OWNER TO ext_events")
        await db.close()
