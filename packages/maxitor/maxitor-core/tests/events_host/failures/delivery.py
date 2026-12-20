"""Receiver delays, process death and blocking a planned withdrawal during delivery."""

import asyncio
import json
import secrets
import time
from tempfile import TemporaryDirectory
from uuid import uuid4

import httpx
import pytest
from maxitor.core.errors import ConflictError
from maxitor.core.extension_api.delivery import SkipParams
from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID
from plugin_database import BIRCH
from plugin_issuer import NOTES
from worker_fixture import Worker, queued

from ..controls import Actor, Barrier, Clock
from ..journal import subscribe_notes
from ..scenario import ack, delivered, fresh, host, invitation, plugin_db, submit, web
from .optional_queue import attempt, drain, held, outcomes, pending, positions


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


async def _skip_timed_out(worker, conn, event_id):
    from maxitor_events.actions.skip_event_action import SkipEventAction

    params = SkipParams(organization=host.ORG, subscriber=NOTES, position=1, event_id=event_id, actor=uuid4())
    assert (await worker.run(SkipEventAction, params)).skipped
    assert await conn.fetchval("SELECT count(*) FROM event_skips") == 1
    assert await conn.fetchval("SELECT acknowledged_mark FROM event_queue_heads") == 2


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
                # The receiver may finish after the worker has given up. Its late receipt cannot advance this queue.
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
                    await _skip_timed_out(worker, conn, ids[0])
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


async def _keep_running(case):
    """One observer is waiting while a separate subscriber and a separate organization advance."""
    # Granting the journal here excludes the first, already accepted event from its own queue.
    await case.journal(True)
    more = await case.submit("notes", count=2)
    (birch,) = await case.submit("notes", org=BIRCH)
    await pending(case, 3, in_flight=1)
    assert await drain(case) == []
    journal = await outcomes(case, ["delivered"] * 2, subscriber=JOURNAL_ID)
    assert [row["event_id"] for row in journal] == [row["id"] for row in more]
    (other,) = await outcomes(case, ["delivered"], org=BIRCH)
    assert other["event_id"] == birch["id"]
    assert await case.count(organization=BIRCH) == await case.mark(organization=BIRCH) == 1
    await case.journal(False)
    await pending(case, 3, in_flight=1)
    return more


async def _lost_ack(case):
    (first,) = await case.submit("notes")
    async with held(case, first, lost=True) as task:
        more = await _keep_running(case)
        assert await case.count() == await case.mark() == 1
        assert await case.skip(1, first["id"]) is None
    assert task.result().status == "retry"
    head = (await outcomes(case, [None] * 3))[0]
    assert head["last_failed_delivery_at"] and head["attempt_id"] is None
    await case.restart()
    await pending(case, 3)
    # Position one committed before the lost reply. Retrying it must leave the counter at three after the drain.
    expected = [row["id"] for row in [first, *more]]
    assert await drain(case, at=head["next_attempt_at"]) == expected
    assert await case.count() == await case.mark() == 3
    await outcomes(case, ["delivered"] * 3)
    await case.restart()
    assert await drain(case) == []
    return await pending(case, 0)


async def _skip_intervening_event(case, later):
    assert await case.skip(4, later["id"]) is None

    async def failure(request):
        assert json.loads(request.content)["id"] == later["id"]
        return httpx.Response(503)

    assert (await case.worker(failure).step()).status == "retry"
    before = await positions(case)
    assert before[-1]["last_failed_delivery_at"]
    assert await case.skip(3, later["id"]) is None
    for options in ({"code": "birch"}, {"actor": "member"}, {"actor": "readonly"}):
        assert await case.skip(4, later["id"], **options) is None
    assert await positions(case) == before
    assert not await case.conn.fetchval("SELECT count(*) FROM event_skips")
    await pending(case, 1)
    decision = await case.skip(4, later["id"])
    assert decision.stopped and await case.skip(4, later["id"]) == decision
    assert await case.conn.fetchval("SELECT count(*) FROM event_skips") == 1
    await outcomes(case, ["delivered"] * 3 + ["skipped"])


async def _intervening_arrival(case, review):
    (later,) = await case.submit("notes")
    await pending(case, 1)
    with pytest.raises(ConflictError) as conflict:
        await case.disable(NOTES, review)
    assert conflict.value.reason == "pending_events"
    await _skip_intervening_event(case, later)
    # A cleared queue does not make the original review valid again.
    with pytest.raises(ConflictError) as stale:
        await case.disable(NOTES, review)
    assert stale.value.reason == "stale_review"
    await pending(case, 0)
    await case.restart()
    assert await case.count() == await case.mark() == 3
    assert (await case.disable(NOTES, await pending(case, 0))).state == "disabled"


async def _worker_exit(root, case):
    (event,) = await case.submit("notes")
    with TemporaryDirectory() as folder:
        gate = Barrier(folder)
        child = Actor(
            root,
            "process.py",
            mode="optional_worker",
            db=dict(app=case.db["app"], ext_events=case.db["ext_events"], package=str(case.db["package"])),
            barrier=folder,
            worker_key=case.worker_key,
        )
        try:
            await gate.reached(child)
            assert (gate.directory / "attempt").read_text() == event["id"]
            original = await attempt(case, event)
            assert (await case.worker().step()).status == "idle"
            await pending(case, 1, in_flight=1)
        finally:
            child.kill()
    # Death releases the PostgreSQL session claim. An uncertain attempt alone cannot authorize a skip.
    assert await case.skip(1, event["id"]) is None
    async with held(case, event, previous=original) as replacement:
        second = await attempt(case, event)
        assert second != original and await case.count() == 1
        replacement.cancel()
    assert replacement.cancelled()
    async with held(case, event, previous=second) as recovered:
        assert await case.count() == 1
    assert recovered.result().status == "delivered"
    await outcomes(case, ["delivered"])
    assert await case.count() == await case.mark() == 1
    await pending(case, 0)


async def optional(root, state, prepare):
    async with prepare(root, state, "optional-planned", variant="mixed") as case:
        review = await _lost_ack(case)
        await _intervening_arrival(case, review)
    async with prepare(root, state, "optional-worker", variant="mixed") as case:
        await _worker_exit(root, case)
    return dict(
        pending=[3, 3, 0, 1, 0],
        in_flight=1,
        saved=3,
        journal=2,
        birch=1,
        skips=1,
        automatic_disablements=0,
        confirmed_disablements=1,
        worker_death_and_cancellation=dict(attempts=3, saved=1),
    )
