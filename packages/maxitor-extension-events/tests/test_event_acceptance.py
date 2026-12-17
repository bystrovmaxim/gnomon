"""Check shared admission and transaction rollback independently of dispatch."""

import asyncio
from datetime import UTC, datetime

import pytest
from events_host import BIRCH, fact, service
from fixtures_events import copies, install, observer, offered, publish, subscribe


@pytest.mark.asyncio
async def test_atomic_rate_and_batch_gate_per_writer(database):
    db = await observer(database)
    try:
        limits = {"MAXITOR_EVENTS_MAX_PER_SECOND": 2, "MAXITOR_EVENTS_MAX_BATCH": 2}
        rows = [fact(), {**fact(), "organization_id": BIRCH}, fact()]
        async with service(database, **limits) as a, service(database, **limits) as b:
            assert (await a.submit(rows)).status_code == 429
            assert not await db.fetchval("SELECT 1 FROM event_submissions WHERE id=$1", rows[0]["id"])
            await db.execute("DELETE FROM event_rate_windows")
            first = await a.submit(rows[:2])
            assert first.status_code == 200, first.text
            assert (await b.submit(rows[2:])).status_code == 429
            assert (await b.submit(rows[:2])).json() == first.json()
            await db.execute("UPDATE event_rate_windows SET window_start=now()-interval '2 seconds'")
            assert (await b.submit(rows[2:])).status_code == 200
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_atomic_copies_and_missing_partition(database):
    db = await observer(database)
    try:
        await publish(db, "QueueEvent")
        for key in ("io.test.first", "io.test.second"):
            _, release = await install(db, key)
            await subscribe(db, release, "QueueEvent")
        first, bad, last = offered("QueueEvent"), {**fact(), "writer": "core"}, offered("QueueEvent")
        async with service(database) as client:
            responses = await asyncio.gather(*(client.submit([first, bad, last]) for _ in range(2)))
            assert all(r.status_code == 200 for r in responses)
            assert responses[0].json() == responses[1].json()
            assert [r["status"] for r in responses[0].json()["results"]] == ["accepted", "refused", "accepted"]
            assert [r["position"] for r in await copies(db, first)] == [1, 1]
            assert [r["position"] for r in await copies(db, last)] == [2, 2]
            assert not await copies(db, bad)
            assert (
                await db.fetchval("SELECT reason_code FROM event_refusals WHERE event_id=$1", bad["id"])
                == "invalid_record"
            )
            partition = "event_deliveries_" + datetime.now(UTC).strftime("%Y%m%d")
            row = offered("QueueEvent")
            await db.execute(f"ALTER TABLE event_deliveries DETACH PARTITION {partition}")
            try:
                assert (await client.submit([row])).status_code == 503
                assert not await db.fetchval("SELECT 1 FROM event_submissions WHERE id=$1", row["id"])
                assert await db.fetchval("SELECT max(next_position) FROM event_queues") == 3
            finally:
                day = datetime.now(UTC).date()
                end = day.fromordinal(day.toordinal() + 1)
                await db.execute(
                    f"ALTER TABLE event_deliveries ATTACH PARTITION {partition} FOR VALUES FROM ('{day}') TO ('{end}')"
                )
            assert (await client.submit([row])).status_code == 200
            assert [r["position"] for r in await copies(db, row)] == [3, 3]
    finally:
        await db.close()
