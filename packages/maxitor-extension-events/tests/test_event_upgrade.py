"""The phase-three ledger, queue data and original identity survive the upgrade."""

from datetime import UTC, datetime, timedelta

import pytest
from events_host import service
from fixtures_events import observer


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
        assert [row[0] for row in versions] == ["1.0.0", "1.3.0", "1.3.0"]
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
