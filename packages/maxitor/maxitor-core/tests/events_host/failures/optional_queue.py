"""Observe queue state without changing it. Only the worker and lifecycle API may resolve positions."""

import asyncio
import json
from contextlib import asynccontextmanager

import httpx
from plugin_database import ATLAS
from plugin_issuer import NOTES


async def positions(case, *, subscriber=None, org=ATLAS, after=0):
    return await case.conn.fetch(
        """SELECT d.position,d.event_acceptance_id::text AS event_id,d.optional_period_id,d.grant_generation,d.enabled_since,
                  d.resolution_code,d.resolved_at,d.attempt_id,d.last_failed_delivery_at,d.next_attempt_at,
                  h.acknowledged_mark
           FROM event_queues q JOIN event_deliveries d ON d.event_queue_id=q.id
           JOIN event_queue_heads h ON h.event_queue_id=q.id
           WHERE q.organization_id=$1 AND q.subscriber_key=$2 AND d.position>$3 ORDER BY d.position""",
        org,
        subscriber or case.subscriber,
        after,
    )


async def outcomes(case, codes, *, after=0, **scope):
    rows = await positions(case, after=after, **scope)
    assert [row["position"] for row in rows] == list(range(after + 1, after + len(codes) + 1))
    assert [row["resolution_code"] for row in rows] == codes
    first = after + 1 + (codes.index(None) if None in codes else len(codes))
    for row in rows:
        assert row["acknowledged_mark"] == first
        if row["resolution_code"]:
            assert row["resolved_at"] and row["attempt_id"] is None
    return rows


async def pending(case, affected, in_flight=0):
    preview = await case.preview(NOTES)
    assert preview.pending_events == affected
    (effect,) = [e for e in preview.event_effects if e.subscriber == case.subscriber and e.writer == NOTES]
    assert (effect.affected, effect.in_flight) == (affected, in_flight)
    if affected:
        assert preview.refusal == "pending_events" and not preview.review
    else:
        assert not preview.refusal and preview.review
    return preview.review


async def attempt(case, event, previous=None):
    """The transport and the durable attempt are two distinct barriers."""
    async with asyncio.timeout(10):
        while True:
            rows = await positions(case)
            (row,) = [row for row in rows if row["event_id"] == event["id"]]
            assert row["resolution_code"] is None and row["acknowledged_mark"] == row["position"]
            if row["attempt_id"] and row["attempt_id"] != previous:
                return row["attempt_id"]


def atlas_observer(request):
    return request.url.path.startswith("/p/optional_observer/api/atlas/")


@asynccontextmanager
async def held(case, event, *, at=None, lost=False, previous=None):
    """Pause an actual reply after the SDK has committed, outside both database transactions."""
    ready = asyncio.Event()
    release = asyncio.Event()

    async def receive(request):
        reply = await case.receive(request)
        if atlas_observer(request):
            assert json.loads(request.content)["id"] == event["id"] and reply.status_code == 200
            ready.set()
            await release.wait()
            if lost:
                raise httpx.ReadError("lost acknowledgement")
        return reply

    async def send():
        worker = case.worker(receive)
        while True:
            result = await worker.step(at)
            if ready.is_set():
                return result
            # Another queue can be chosen first, including a second recipient of this event.
            assert result.status == "delivered"

    async with asyncio.TaskGroup() as group:
        task = group.create_task(send())
        try:
            async with asyncio.timeout(20):
                await ready.wait()
            await attempt(case, event, previous)
            yield task
        finally:
            release.set()


async def drain(case, *, at=None):
    """Return the Atlas observer's actual calls while allowing all other due queues to progress."""
    seen = []

    async def receive(request):
        if atlas_observer(request):
            seen.append(json.loads(request.content)["id"])
        return await case.receive(request)

    worker = case.worker(receive)
    while True:
        result = await worker.step(at)
        if result.status == "idle":
            return seen
        assert result.status == "delivered"
