"""Faults 10 to 13. Exercise real process death and a delayed authorized Notes request."""

import asyncio
import json
import secrets
import time
from tempfile import TemporaryDirectory
from uuid import uuid4

import httpx
from maxitor.core.extension_api.delivery import SkipParams
from plugin_issuer import NOTES
from worker_fixture import Worker, queued

from ..controls import Actor, Barrier, Clock
from ..journal import subscribe_notes
from ..scenario import ack, delivered, fresh, host, invitation, plugin_db, submit, web


async def crash_worker(root, state):
    async with fresh(root, state, "worker") as (db, conn, _):
        rows = await queued(db, conn, "WorkerCrash", count=2)
        ids = [r["id"] for r in rows]
        with TemporaryDirectory(dir=root) as folder:
            gate = Barrier(folder)
            child = Actor(root, "process.py", mode="worker", db={**db, "package": str(db["package"])}, barrier=folder)
            try:
                await gate.reached(child)
                assert (gate.directory / "attempt").read_text() == ids[0]

                async def forbidden(_):
                    raise AssertionError("Second worker entered a held queue")

                other = Worker(db, forbidden)
                assert (await other.step()).status == "idle"
            finally:
                child.kill()
        seen = await delivered(db, ids)
        return dict(expected=ids, actual=seen, attempts=[ids[0], *seen], competing="idle")


async def invitations(root, db, conn, count):
    dsn = await asyncio.to_thread(plugin_db, root, db, "notes")
    await subscribe_notes(root, conn)
    rows = [invitation() for _ in range(count)]
    await submit(db, rows, **web(secrets.token_hex(24)))
    return dsn, [row["id"] for row in rows]


async def completed(root, dsn, body):
    return await asyncio.to_thread(Actor(root, "plugin.py", plugin="notes", dsn=dsn, row=body).wait)


async def late(root, state, mode):
    async with fresh(root, state, mode) as (db, conn, _):
        dsn, ids = await invitations(root, db, conn, 2)
        clock = Clock()
        seen = []
        with TemporaryDirectory(dir=root) as path:
            gate = Barrier(path)
            process = []

            async def request(request):
                body = json.loads(request.content)
                seen.append(body["id"])
                child = Actor(root, "plugin.py", plugin="notes", dsn=dsn, row=body, pause=path)
                process.append(child)
                await gate.reached(child)
                while child.process.poll() is None:
                    await asyncio.sleep(0.02)
                return ack(body)

            async def mark():
                return await conn.fetchval("SELECT acknowledged_mark FROM event_queue_heads")

            async def resume():
                before = await mark()
                gate.release()
                late_result = await asyncio.to_thread(process[0].wait)
                assert late_result["reply"] == {"id": ids[0], "received": True}
                assert await mark() == before
                return late_result

            try:
                start = time.monotonic()
                worker = Worker(db, request)
                assert worker.gateway.deadline == 30
                outcome = await worker.step(clock.now)
                elapsed = time.monotonic() - start
                assert outcome.status == "retry" and 29.9 <= elapsed < 36 and await mark() == 1
                assert process and (gate.directory / "entered").exists()
                if mode != "retry":
                    from maxitor_events.actions.skip_event_action import SkipEventAction

                    params = SkipParams(
                        organization=host.ORG, subscriber=NOTES, position=1, event_id=ids[0], actor=uuid4()
                    )
                    assert (await worker.run(SkipEventAction, params)).skipped
                    assert await conn.fetchval("SELECT count(*) FROM event_skips") == 1 and await mark() == 2
                if mode == "before":
                    assert (await resume())["count"] == 1

                async def normal(request):
                    body = json.loads(request.content)
                    seen.append(body["id"])
                    reply = await completed(root, dsn, body)
                    results.append(reply)
                    return ack(body)

                results = []
                next_worker = Worker(db, normal)
                schedule = ids if mode == "retry" else ids[1:]
                for _ in schedule:
                    assert (await next_worker.step(clock.advance(minutes=2))).status == "delivered"
                assert seen == [ids[0], *schedule] and await mark() == 3
                final = results[-1]
                if mode != "before":
                    assert await resume() == {**final, "reply": {"id": ids[0], "received": True}}
                assert final["mark"] == 2 and final["receipts"] == ids[1:]
                assert final["count"] == (1 if mode == "after" else 2)
                assert (await next_worker.step(clock.advance(days=1))).status == "idle"
                return dict(
                    expected=ids,
                    attempts=seen,
                    seconds=round(elapsed, 2),
                    count=final["count"],
                    mark=final["mark"],
                    receipts=final["receipts"],
                    compliance=await conn.fetchval("SELECT count(*) FROM event_skips"),
                )
            finally:
                gate.release()
                for child in process:
                    if child.process.poll() is None:
                        child.kill()


async def receiver_death(root, state):
    from maxitor_events.actions.maintain_partitions_action import MaintainParams, MaintainPartitionsAction

    async with fresh(root, state, "receiver") as (db, conn, _):
        dsn, ids = await invitations(root, db, conn, 1)
        seen = []
        receipt = []

        async def receiver(request):
            body = json.loads(request.content)
            seen.append(body["id"])
            if len(seen) == 1:
                with TemporaryDirectory(dir=root) as folder:
                    gate = Barrier(folder)
                    child = Actor(root, "plugin.py", plugin="notes", dsn=dsn, row=body, committed=folder)
                    try:
                        await gate.reached(child)
                    finally:
                        child.kill()
                raise httpx.ReadError("connection closed")
            receipt.append(await completed(root, dsn, body))
            return ack(body)

        worker = Worker(db, receiver)
        clock = Clock()
        assert (await worker.step(clock.now)).status == "retry"
        future = clock.advance(days=15)
        await worker.run(MaintainPartitionsAction, MaintainParams(today=future.date(), keep_days=0))
        assert await conn.fetchval("SELECT count(*) FROM event_deliveries WHERE resolved_at IS NULL") == 1
        assert (await worker.step(future)).status == "delivered"
        assert seen == ids * 2 and receipt[0]["count"] == 1 and receipt[0]["receipts"] == ids
        return dict(expected=ids, attempts=seen, days=15, actual=receipt[0]["receipts"], effects=receipt[0]["count"])


async def backoff(root, state):
    async with fresh(root, state, "backoff") as (db, conn, _):
        rows = await queued(db, conn, "Backoff", count=2, subscribers=("io.test.fast", "io.test.slow"))
        seen = []

        async def fail(request):
            seen.append(json.loads(request.content)["id"])
            return httpx.Response(503)

        worker = Worker(db, fail)
        clock = Clock()
        clock.advance(seconds=20)
        delays = []
        for i in range(15):
            result = await worker.step(clock.now)
            assert result.status == "retry" and result.delay == min(3600, 2**i)
            delays.append(result.delay)
            if not i:
                await delivered(db, [r["id"] for r in rows], at=clock.now)
            assert (await worker.step(clock.advance(seconds=result.delay - 1))).status == "idle"
            clock.advance(seconds=1)
        assert seen == [rows[0]["id"]] * 15
        ids = await delivered(db, [r["id"] for r in rows], at=clock.now)
        return dict(delays=delays, attempts=seen, actual=ids)
