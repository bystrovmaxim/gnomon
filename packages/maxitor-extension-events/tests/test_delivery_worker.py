"""Competing workers, independent queues, retry deadlines and late responses."""

import asyncio
import json
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import httpx
import pytest
from events_host import ORG, WRITER, service
from fixtures_events import BEGIN, Message, observer
from maxitor.core.extension_api.delivery import LIFECYCLE_LOCK, EndPeriodParams, PendingParams, TargetResult
from maxitor_plugin_sdk.events.received_any_event import ReceivedAnyEvent
from maxitor_plugin_sdk.events.received_event import ReceivedEvent
from pydantic import TypeAdapter
from worker_fixture import Worker, queued

from aoa.action_machine.exceptions.handle_error import HandleError
from aoa.action_machine.resources.postgres import PostgresPool


def receipt(body):
    return httpx.Response(200, json={"id": body["id"], "received": True})


async def _inspect_outstanding_attempt(db, intake, period):
    # A lifecycle change and an administrator inspection must both proceed while the receiver holds its reply.
    async with db.transaction():
        await db.execute("SET LOCAL lock_timeout='2s'")
        await db.execute("SELECT pg_advisory_xact_lock($1,hashtext($2))", LIFECYCLE_LOCK, ORG)
        await db.execute("SELECT id FROM event_queue_heads FOR UPDATE NOWAIT")
        attempt = await db.fetchval("SELECT attempt_id FROM event_deliveries WHERE position=1")
        assert attempt
        status = await intake.status(UUID(ORG))
        (head,) = status.queues
        assert head.in_flight and not head.can_skip and head.writer == WRITER
        # Core needs private evidence for authorization. It must disappear when diagnostics are serialized.
        assert head.head.optional_period_id == period
        assert all(text not in status.model_dump_json() for text in (str(period), str(attempt), "Coffee"))
        assert type(head).model_validate({**head.model_dump(), "error": "raw diagnostic"}).error is None
        check = PendingParams(organization=ORG, subscriber="io.test.reader", since=BEGIN, rules=(), writers=(WRITER,))
        pending = await asyncio.wait_for(intake.pending(check), 2)
        assert pending.blocked == {"ProtectedEvent": 3}
        assert pending.by_writer == {WRITER: 3} and pending.in_flight == {WRITER: 1}
        assert pending.boundary == 6 and pending.digest
        assert "Coffee" not in pending.model_dump_json()


async def _assert_session_released(pool):
    # The pool has one connection, so the borrower sees exactly the session the worker returned.
    conn = await pool.acquire()
    try:
        assert not await conn.fetchval("SELECT 1 FROM pg_locks WHERE locktype='advisory' AND pid=pg_backend_pid()")
    finally:
        await pool.release(conn)


@pytest.mark.parametrize("database", ["guarded"], indirect=True)
async def test_live_attempt_is_visible_without_holding_the_lifecycle_or_head_lock(database):
    db = await observer(database)
    sent, release = asyncio.Event(), asyncio.Event()
    resources, requests = {}, []
    period = uuid4()

    async def stalled(request):
        payload = json.loads(request.content)
        assert "optional_period_id" not in payload and "attempt_id" not in payload
        requests.append(payload["id"])
        sent.set()
        await release.wait()
        return receipt(payload)

    try:
        rows = await queued(database, db, "ProtectedEvent", count=5)
        # The first three positions share one grant. The final two must stay deliverable when that grant ends.
        await db.execute("UPDATE event_deliveries SET optional_period_id=$1 WHERE position<=3", period)
        await db.execute("""UPDATE event_acceptances a SET writer_key='core'
                          FROM event_deliveries d WHERE a.id=d.event_acceptance_id AND d.position>3""")
        await db.execute("""UPDATE event_deliveries SET body=(body::jsonb || jsonb_build_object('writer','core'))::text
                          WHERE position>3""")
        async with (
            service(database, resources=resources),
            PostgresPool(database["ext_events"], min_size=1, max_size=1) as pool,
        ):
            intake = resources["intake"]
            worker = Worker(database, stalled, pool=pool)
            owner = asyncio.create_task(worker.step())
            try:
                await asyncio.wait_for(sent.wait(), 3)
                await _inspect_outstanding_attempt(db, intake, period)
                # The session claim still keeps a second worker off this head despite both guards being free.
                assert (await Worker(database, stalled).step()).status == "idle"
                end = EndPeriodParams(organization=ORG, subscriber="io.test.reader", periods=(period,))
                assert (await intake.reconcile(end)).resolved == 3
            finally:
                release.set()
                await asyncio.wait_for(owner, 3)
            assert requests == [rows[0]["id"]]
            assert (
                await db.fetchval(
                    "SELECT count(*) FROM event_deliveries WHERE resolution_code='revoked' AND attempt_id IS NULL"
                )
                == 3
            )
            assert await db.fetchval("SELECT acknowledged_mark FROM event_queue_heads") == 4
            assert not await db.fetchval("SELECT 1 FROM event_skips")
            for _ in range(2):
                assert (await worker.step()).status == "delivered"
            assert requests == [rows[0]["id"], rows[3]["id"], rows[4]["id"]]
            result = await intake.status(UUID(ORG))
            assert not result.queues
            assert {row.writer: (row.delivered, row.revoked) for row in result.resolutions} == {
                "core": (2, 0),
                WRITER: (0, 3),
            }
            await _assert_session_released(pool)
    finally:
        release.set()
        await db.close()


@pytest.mark.parametrize("database", ["rollback"], indirect=True)
async def test_transport_handoff_is_guarded_and_a_rolled_back_dispatch_releases_the_session(database, monkeypatch):
    from maxitor_events.storage.events_storage import EventsStorage

    db = await observer(database)
    entered, transmit = asyncio.Event(), asyncio.Event()
    sent, retained = [], []

    class DelayedBody(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request):
            # Entering the transport precedes the handoff. The worker must guard the entire upload.
            entered.set()
            await transmit.wait()
            body = json.loads(await request.aread())
            sent.append(body["id"])
            return receipt(body)

    dispatched, close = EventsStorage.dispatched, EventsStorage.close

    async def abort_after_send(self, item, attempt, at):
        await dispatched(self, item, attempt, at)
        raise RuntimeError("failed to commit handoff")

    async def check_release(self):
        # A pool reset would release leaked advisory locks and hide the rollback defect.
        retained.append(
            await self._fetchval("SELECT count(*) FROM pg_locks WHERE locktype='advisory' AND pid=pg_backend_pid()")
        )
        await close(self)

    try:
        (first,) = await queued(database, db, "DispatchRollback", count=1)
        async with PostgresPool(database["ext_events"], min_size=1, max_size=1) as pool:
            worker = Worker(database, None, pool=pool)
            worker.gateway.transport = DelayedBody()
            monkeypatch.setattr(EventsStorage, "close", check_release)
            with monkeypatch.context() as patch:
                patch.setattr(EventsStorage, "dispatched", abort_after_send)
                task = asyncio.create_task(worker.step())
                try:
                    await asyncio.wait_for(entered.wait(), 3)
                    assert not await db.fetchval(
                        "SELECT pg_try_advisory_xact_lock($1,hashtext($2))", LIFECYCLE_LOCK, ORG
                    )
                    assert not await db.fetchval("SELECT attempt_id FROM event_deliveries")
                    assert not sent
                finally:
                    transmit.set()
                    with pytest.raises(RuntimeError, match="failed to commit handoff"):
                        await task
            assert await db.fetchval("SELECT attempt_id IS NULL AND resolved_at IS NULL FROM event_deliveries")
            assert (await worker.step()).status == "delivered"
            assert sent == [first["id"], first["id"]]
            assert retained == [0, 0]
    finally:
        transmit.set()
        await db.close()


@pytest.mark.parametrize("database", ["preflight_failure"], indirect=True)
async def test_connection_error_before_the_body_is_requested_is_not_a_failed_send(database):
    db = await observer(database)

    class Refused(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request):
            # The receiver never saw a body. This failure must not authorize an administrator skip.
            raise httpx.ConnectError("connection refused")

    try:
        await queued(database, db, "OfflineBeforeHandoff", count=1)
        worker = Worker(database, None)
        worker.gateway.transport = Refused()
        assert (await worker.step()).status == "retry"
        assert await db.fetchval("SELECT attempt_id IS NULL AND last_failed_delivery_at IS NULL FROM event_deliveries")
    finally:
        await db.close()


@pytest.mark.parametrize("database", ["lost_session"], indirect=True)
async def test_lost_session_releases_the_uncertain_position_for_an_immediate_replacement(database, monkeypatch):
    from maxitor_events.storage.events_storage import EventsStorage

    db = await observer(database)
    dispatch = EventsStorage.dispatched
    held, release = asyncio.Event(), asyncio.Event()
    owners, calls = [], []

    async def capture_owner(self, item, attempt, at):
        await dispatch(self, item, attempt, at)
        owners.append((await self._fetchval("SELECT pg_backend_pid()"), attempt))

    async def receive(request):
        body = json.loads(request.content)
        calls.append(body)
        if len(calls) == 1:
            held.set()
            await release.wait()
        return receipt(body)

    try:
        await queued(database, db, "LostSession", count=1)
        monkeypatch.setattr(EventsStorage, "dispatched", capture_owner)
        first = asyncio.create_task(Worker(database, receive).step())
        try:
            await asyncio.wait_for(held.wait(), 3)
            # An HTTP call can arrive before its attempt is durable. Kill the sender only after the commit.
            async with asyncio.timeout(3):
                while not await db.fetchval("SELECT attempt_id FROM event_deliveries"):
                    await asyncio.sleep(0.01)
            # Only this test's private worker session on its own disposable server.
            assert await db.fetchval("SELECT pg_terminate_backend($1, 2000)", owners[0][0])
            assert (await Worker(database, receive).step()).status == "delivered"
            assert len(owners) == 2 and owners[0][1] != owners[1][1]
            assert calls[0] == calls[1]
        finally:
            release.set()
            with pytest.raises(HandleError):
                await asyncio.wait_for(first, 2)
        assert await db.fetchval("SELECT acknowledged_mark FROM event_queue_heads") == 2
        assert await db.fetchval("SELECT resolution_code='delivered' AND attempt_id IS NULL FROM event_deliveries")
    finally:
        release.set()
        await db.close()


@pytest.mark.parametrize("database", ["review"], indirect=True)
async def test_review_retains_the_original_branch_kind_and_never_closes_old_lifetimes(database):
    db = await observer(database)
    resources = {}
    try:
        await queued(database, db, "ReviewEvent", count=2)
        period = uuid4()
        await db.execute("UPDATE event_deliveries SET optional_period_id=$1 WHERE position=2", period)
        schema = TypeAdapter(ReceivedAnyEvent | ReceivedEvent[Message]).json_schema()
        rule = {
            "from": WRITER,
            "events": ["ReviewEvent"],
            "channels": "any",
            "levels": "any",
            "receiver": "/events/input",
            "schema": schema,
        }
        named, wide = json.dumps(rule), json.dumps({**rule, "events": "any"})
        # Both receivers accept the current fields. Changing the branch still changes the reviewed permission.
        check = PendingParams(organization=ORG, subscriber="io.test.reader", since=BEGIN, rules=(wide, named))
        async with service(database, resources=resources):
            pending = resources["intake"].pending
            result = await pending(check)
            assert result.blocked == {"ReviewEvent": 1}
            assert result.reasons == {WRITER: "dependency_kind_changed"}
            repaired = json.dumps({**rule, "receiver": "/events/repaired"})
            assert (await pending(check.model_copy(update={"rules": (repaired,)}))).blocked == result.blocked
            assert await db.fetchval("SELECT count(*) FROM event_deliveries WHERE receiver='/events/input'") == 2
            assert (await pending(check.model_copy(update={"rules": (wide,)}))).blocked == {"ReviewEvent": 2}
            optional = check.model_copy(update={"optional_writers": (WRITER,), "periods": (period,)})
            assert (await pending(optional)).blocked == {"ReviewEvent": 1}
            assert (await pending(optional)).digest != result.digest
            assert (await pending(optional.model_copy(update={"periods": (uuid4(),)}))).blocked == {"ReviewEvent": 2}
            assert not (await pending(check.model_copy(update={"since": BEGIN + timedelta(days=1)}))).blocked
            assert not (await pending(check.model_copy(update={"writers": ("core",)}))).blocked
            assert await db.fetchval("SELECT count(*) FROM event_deliveries WHERE resolved_at IS NULL") == 2
            assert await db.fetchval("SELECT acknowledged_mark FROM event_queue_heads") == 1
    finally:
        await db.close()


@pytest.mark.parametrize("database", ["settlement"], indirect=True)
async def test_reply_requires_a_fresh_target_and_the_exact_attempt(database):
    db = await observer(database)
    period, replacement = uuid4(), uuid4()
    targets, sent = [], []

    async def target(request):
        targets.append(request)
        assert request.optional_period_id == period
        if request.settlement:
            return TargetResult(status="revoked")
        return TargetResult(
            status="ready", endpoint="http://127.0.0.1:8000/p/reader/api/atlas/events/input", token="test"
        )

    async def reply(request):
        payload = json.loads(request.content)
        sent.append(payload["id"])
        if len(sent) == 1:
            # Simulate a replacement owner before the original response reaches settlement.
            async with asyncio.timeout(2):
                while not await db.fetchval("SELECT attempt_id FROM event_deliveries WHERE position=1"):
                    await asyncio.sleep(0.01)
            await db.execute("UPDATE event_deliveries SET attempt_id=$1 WHERE position=1", replacement)
        return receipt(payload)

    try:
        await queued(database, db, "SettlementEvent", count=2)
        await db.execute("UPDATE event_deliveries SET optional_period_id=$1", period)
        worker = Worker(database, reply, resolve=target)
        assert (await worker.step()).status == "idle"
        assert await db.fetchval("SELECT attempt_id FROM event_deliveries WHERE position=1") == replacement
        assert len(targets) == 1 and not targets[0].settlement
        assert (await worker.step()).status == "revoked"
        assert [item.settlement for item in targets] == [False, False, True]
        assert len(sent) == 2 and sent[0] == sent[1]
        assert await db.fetchval("SELECT count(*) FROM event_deliveries WHERE resolution_code='revoked'") == 2
    finally:
        await db.close()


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
        # Six accepted copies produce seven calls because the cancelled position is retried once.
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
            # Require a JSON boolean even though Python equates 1 and True.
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
            # Force the old response to arrive after another worker has advanced the queue.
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
