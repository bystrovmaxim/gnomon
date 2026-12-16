"""Competing workers, independent queues, retry deadlines and late responses."""

import asyncio
import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fixtures_events import observer
from worker_fixture import Worker, queued


def receipt(body):
    return httpx.Response(200, json={"id": body["id"], "received": True})


async def test_dead_owner_does_not_advance_another_queue(database):
    db = await observer(database)
    started, resume = asyncio.Event(), asyncio.Event()
    seen = []

    async def call(request):
        body = json.loads(request.content)
        seen.append(body)
        if len(seen) == 1:
            started.set()
            await resume.wait()
        return receipt(body)

    try:
        await queued(database, db, "CompetitionEvent", subscribers=("io.test.left", "io.test.right"))
        a, b = Worker(database, call), Worker(database, call)
        owner = asyncio.create_task(a.step())
        await asyncio.wait_for(started.wait(), 3)
        assert (await b.step()).status == "delivered"
        assert seen[0]["position"] == seen[1]["position"] == 1
        owner.cancel()
        with pytest.raises(asyncio.CancelledError):
            await owner
        for _ in range(5):
            assert (await b.step()).status == "delivered"
        assert (await b.step()).status == "idle"
        assert sorted(x["position"] for x in seen) == [1, 1, 1, 2, 2, 3, 3]
        assert await db.fetchval("SELECT min(acknowledged_mark) FROM event_queue_heads") == 4
    finally:
        resume.set()
        await db.close()


@pytest.mark.parametrize("database", ["retry"], indirect=True)
async def test_backoff_preserves_original_envelope_and_never_skips(database):
    db = await observer(database)
    seen = []

    async def fail(request):
        row = json.loads(request.content)
        seen.append(row)
        if len(seen) == 1:
            raise httpx.ReadError("lost reply")
        if len(seen) == 2:
            return httpx.Response(200, json={"received": True, "id": "wrong"})
        if len(seen) == 3:
            return httpx.Response(200, json={"received": 1, "id": row["id"]})
        return httpx.Response(500)

    try:
        rows = await queued(database, db, "BlockedEvent", subscribers=("io.test.blocked",))
        now = datetime.now(UTC) + timedelta(seconds=10)
        worker = Worker(database, fail)
        for count in range(15):
            outcome = await worker.step(now)
            assert outcome.status == "retry"
            delay = min(3600, 2**count)
            assert outcome.delay == delay
            assert (await worker.step(now + timedelta(seconds=delay - 1))).status == "idle"
            now += timedelta(seconds=delay)
        assert len(seen) == 15 and seen[0]["id"] == rows[0]["id"] and seen == [seen[0]] * 15
        assert seen[0]["envelope_kind"] == "named" and seen[0]["fields"] == {"title": "Coffee"}

        async def ok(request):
            return receipt(json.loads(request.content))

        for _ in range(3):
            assert (await Worker(database, ok).step(now)).status == "delivered"
    finally:
        await db.close()


@pytest.mark.parametrize("database", ["timeout"], indirect=True)
async def test_timeout_and_detached_late_response(database, monkeypatch):
    from maxitor_events.gateways.receiver_gateway import ReceiverGateway

    db = await observer(database)
    release = asyncio.Event()
    assert ReceiverGateway.deadline == 30
    monkeypatch.setattr(ReceiverGateway, "deadline", 0.04)

    async def hung(request):
        try:
            await asyncio.sleep(3)
        except asyncio.CancelledError:
            await release.wait()
        return receipt(json.loads(request.content))

    async def ok(request):
        return receipt(json.loads(request.content))

    try:
        await queued(database, db, "TimeoutEvent", count=2, subscribers=("io.test.slow",))
        now = datetime.now(UTC)
        assert (await asyncio.wait_for(Worker(database, hung).step(now), 1)).status == "retry"
        assert (await Worker(database, ok).step(now + timedelta(seconds=5))).status == "delivered"
        release.set()
        await asyncio.sleep(0.04)
        assert await db.fetchval("SELECT count(*) FROM event_deliveries WHERE resolved_at IS NULL") == 1
    finally:
        release.set()
        await db.close()
