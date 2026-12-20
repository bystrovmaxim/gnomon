"""An operator can resolve only the displayed failing position, even with a lost reply."""

import asyncio
import json
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import httpx
import pytest
from events_host import ORG, WRITER, service
from fixtures_events import BEGIN, grant, observer
from maxitor.core.extension_api.delivery import EndPeriodParams, TargetResult
from maxitor.core.plugins.storage.plugins_storage import PluginsStorage
from pydantic import ValidationError
from worker_fixture import Worker, queued


def test_closure_scope_must_identify_one_authority():
    target = {"organization": ORG, "subscriber": "io.test.reader"}
    period = uuid4()
    assert EndPeriodParams(**target, periods=(period,)).periods == (period,)
    for invalid in (
        {},
        {"grant": uuid4()},
        {"periods": (period,), "since": BEGIN},
        {"periods": (period,), "grant": uuid4()},
        {"periods": (period, period)},
    ):
        with pytest.raises(ValidationError):
            EndPeriodParams(**target, **invalid)


@pytest.mark.parametrize("database", ["lookup"], indirect=True)
async def test_lookup_failure_alone_cannot_authorize_a_skip(database):
    from maxitor.core.extension_api.delivery import SkipParams
    from maxitor_events.actions.skip_event_action import SkipEventAction

    db = await observer(database)

    async def missing(_):
        return TargetResult(status="offline")

    try:
        (first,) = await queued(database, db, "OfflineLookup", count=1)
        worker = Worker(database, None, resolve=missing)
        assert (await worker.step()).status == "retry"
        target = SkipParams(
            organization=ORG, subscriber="io.test.reader", position=1, event_id=first["id"], actor=uuid4()
        )
        assert not (await worker.run(SkipEventAction, target)).skipped
        assert not await db.fetchval("SELECT 1 FROM event_skips")
        assert not await db.fetchval("SELECT last_failed_delivery_at FROM event_deliveries")
    finally:
        await db.close()


@pytest.mark.parametrize("database", ["retry_skip"], indirect=True)
async def test_skip_during_a_retry_requires_a_prior_failed_send_and_the_verified_period(database):
    from maxitor.core.extension_api.delivery import SkipParams
    from maxitor_events.actions.skip_event_action import SkipEventAction

    db = await observer(database)
    period = uuid4()
    sent, release = asyncio.Event(), asyncio.Event()
    deliveries = []

    async def receiver(request):
        payload = json.loads(request.content)
        deliveries.append(payload["id"])
        if len(deliveries) == 1:
            raise httpx.ReadError("lost reply")
        sent.set()
        await release.wait()
        return httpx.Response(200, json={"received": True, "id": payload["id"]})

    try:
        first, second = await queued(database, db, "VerifiedSkip", count=2)
        await db.execute("UPDATE event_deliveries SET optional_period_id=$1", period)
        worker = Worker(database, receiver)
        target = SkipParams(
            organization=ORG,
            subscriber="io.test.reader",
            position=1,
            event_id=first["id"],
            actor=uuid4(),
            expected_period=period,
        )
        assert not (await worker.run(SkipEventAction, target)).skipped
        assert (await worker.step()).status == "retry"
        for invalid in ({"repeat_only": True}, {"expected_period": uuid4()}, {"expected_period": None}):
            assert not (await worker.run(SkipEventAction, target.model_copy(update=invalid))).skipped
        retry = asyncio.create_task(worker.step(datetime.now(UTC) + timedelta(seconds=10)))
        try:
            await asyncio.wait_for(sent.wait(), 2)
            answer = await asyncio.wait_for(worker.run(SkipEventAction, target), 2)
            assert answer.skipped
            assert await worker.run(SkipEventAction, target.model_copy(update={"repeat_only": True})) == answer
        finally:
            release.set()
            assert (await asyncio.wait_for(retry, 2)).status == "idle"
        assert await db.fetchval("SELECT count(*) FROM event_skips") == 1
        assert await db.fetchval("SELECT acknowledged_mark FROM event_queue_heads") == 2
        assert (await worker.step()).status == "delivered"
        assert deliveries == [first["id"], first["id"], second["id"]]
        end = EndPeriodParams(organization=ORG, subscriber="io.test.reader", periods=(period,))
        async with service(database, resources=(resources := {})):
            assert (await resources["intake"].reconcile(end)).resolved == 0
            (observed,) = (await resources["intake"].status(UUID(ORG))).resolutions
            assert (observed.delivered, observed.skipped, observed.revoked) == (1, 1, 0)
    finally:
        release.set()
        await db.close()


@pytest.mark.parametrize("database", ["mixed"], indirect=True)
async def test_closing_position_42_keeps_41_at_the_head_and_releases_43_in_order(database):
    db = await observer(database)
    resources, positions = {}, []
    period = uuid4()

    async def receive(request):
        body = json.loads(request.content)
        positions.append(body["position"])
        return httpx.Response(200, json={"id": body["id"], "received": True})

    try:
        await queued(database, db, "MixedEvent")
        await db.execute(
            "UPDATE event_deliveries SET position=position+40, optional_period_id=CASE WHEN position=2 THEN $1::uuid END",
            period,
        )
        await db.execute("UPDATE event_queues SET next_position=44")
        await db.execute("UPDATE event_queue_heads SET acknowledged_mark=41")
        await db.execute(
            "UPDATE event_acceptances a SET writer_key='core' FROM event_deliveries d WHERE a.id=d.event_acceptance_id AND d.position=41"
        )
        await db.execute("""UPDATE event_deliveries d SET body=(d.body::jsonb ||
            jsonb_build_object('writer',a.writer_key,'position',d.position,'acknowledged_mark',41))::text
            FROM event_acceptances a WHERE d.event_acceptance_id=a.id""")
        end = EndPeriodParams(organization=ORG, subscriber="io.test.reader", periods=(period,))
        async with service(database, resources=resources):
            intake = resources["intake"]
            assert (await intake.reconcile(end)).resolved == 1
            assert (await intake.reconcile(end)).resolved == 0
            assert await db.fetchval("SELECT acknowledged_mark FROM event_queue_heads") == 41
            worker = Worker(database, receive)
            assert (await worker.step()).status == "delivered"
            assert await db.fetchval("SELECT acknowledged_mark FROM event_queue_heads") == 43
            assert (await worker.step()).status == "delivered"
            assert positions == [41, 43]
            assert await db.fetchval("SELECT acknowledged_mark FROM event_queue_heads") == 44
            assert not await db.fetchval("SELECT 1 FROM event_skips")
            status = await intake.status(UUID(ORG))
            assert not status.queues
            assert {r.writer: (r.delivered, r.revoked) for r in status.resolutions} == {"core": (1, 0), WRITER: (1, 1)}
    finally:
        await db.close()


@pytest.mark.parametrize("database", ["selective_first", "whole_first"], indirect=True)
async def test_first_committed_closure_reason_survives_reordered_replay(database, request):
    db = await observer(database)
    resources = {}
    try:
        await queued(database, db, "RaceEvent")
        period = uuid4()
        await db.execute("UPDATE event_deliveries SET optional_period_id=$1 WHERE position=2", period)
        selective = EndPeriodParams(organization=ORG, subscriber="io.test.reader", periods=(period,))
        whole = EndPeriodParams(organization=ORG, subscriber="io.test.reader", since=BEGIN)
        first = request.node.callspec.params["database"] == "selective_first"
        operations = (selective, whole) if first else (whole, selective)
        async with service(database, resources=resources):
            assert [(await resources["intake"].reconcile(op)).resolved for op in operations] == (
                [1, 2] if first else [3, 0]
            )
        async with service(database, resources=resources):
            for op in reversed(operations):
                assert not (await resources["intake"].reconcile(op)).resolved
            (row,) = (await resources["intake"].status(UUID(ORG))).resolutions
            assert (row.revoked, row.ineligible, row.skipped) == ((1, 2, 0) if first else (0, 3, 0))
            assert await db.fetchval("SELECT acknowledged_mark FROM event_queue_heads") == 4
    finally:
        await db.close()


async def test_failing_only_skip_is_atomic_and_exact(database):
    from maxitor.core.extension_api.delivery import SkipParams
    from maxitor_events.actions.skip_event_action import SkipEventAction

    db = await observer(database)
    seen = []

    async def offline(request):
        seen.append(json.loads(request.content)["id"])
        raise httpx.ReadTimeout("offline")

    try:
        first, last = await queued(database, db, "SkipEvent", count=2)
        worker = Worker(database, offline)
        target = SkipParams(
            organization=ORG, subscriber="io.test.reader", position=1, event_id=first["id"], actor=uuid4()
        )
        assert not (await worker.run(SkipEventAction, target)).skipped
        assert (await worker.step()).status == "retry"
        assert not (await worker.run(SkipEventAction, target.model_copy(update={"event_id": uuid4()}))).skipped
        await db.execute(
            "CREATE FUNCTION refuse_skip() RETURNS trigger LANGUAGE plpgsql AS $$BEGIN RAISE EXCEPTION 'abort'; END$$;"
            "CREATE CONSTRAINT TRIGGER no_skip AFTER INSERT ON event_skips DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION refuse_skip()"
        )
        with pytest.raises(Exception, match="abort"):
            await worker.run(SkipEventAction, target)
        await db.execute("DROP TRIGGER no_skip ON event_skips")
        assert await db.fetchval("SELECT acknowledged_mark FROM event_queue_heads") == 1
        a, b = await asyncio.gather(*(worker.run(SkipEventAction, target) for _ in range(2)))
        assert a.skipped and b.skipped and a.fact_id == b.fact_id
        assert await db.fetchval("SELECT count(*) FROM event_skips") == 1
        assert (
            await db.fetchval(
                "SELECT acknowledged_mark FROM event_queue_heads h JOIN event_queues q ON q.id=h.event_queue_id WHERE q.subscriber_key='io.test.reader'"
            )
            == 2
        )
        assert (await worker.step()).status == "retry"
        assert seen == [first["id"], last["id"]]
    finally:
        await db.close()


@pytest.mark.parametrize("database", ["late"], indirect=True)
async def test_late_reply_after_an_offline_skip_cannot_advance_the_next_head(database, monkeypatch):
    from events_host import service
    from maxitor.core.extension_api.delivery import SkipParams
    from maxitor_events.gateways.receiver_gateway import ReceiverGateway

    db = await observer(database)
    resume = asyncio.Event()
    finished = asyncio.Event()
    monkeypatch.setattr(ReceiverGateway, "deadline", 0.04)
    seen = []

    async def late(request):
        event = json.loads(request.content)
        seen.append(event["id"])
        try:
            await asyncio.sleep(2)
        except asyncio.CancelledError:
            await resume.wait()
        finished.set()
        return httpx.Response(200, json={"id": event["id"], "received": True})

    try:
        first, second = await queued(database, db, "OfflineEvent", count=2)
        worker = Worker(database, late)
        assert (await worker.step()).status == "retry"
        resources = {}
        async with service(database, resources=resources):
            target = SkipParams(
                organization=ORG, subscriber="io.test.reader", position=1, event_id=first["id"], actor=uuid4()
            )
            await grant(db)
            store = PluginsStorage(connection_params=database["app"])
            await store.open()
            try:
                async with store.event_period(ORG):
                    answer = await resources["intake"].skip(target, store)
                    assert answer.skipped
                    assert (await resources["intake"].skip(target, store)) == answer
                    repeated = await resources["intake"].skip_failed(
                        store,
                        organization=target.organization,
                        subscriber=target.subscriber,
                        actor=target.actor,
                        event_id=target.event_id,
                        position=target.position,
                    )
                    assert not repeated.skipped and not repeated.fact_id
            finally:
                await store.close()
            facts = await db.fetch("SELECT body FROM event_deliveries WHERE channel_code='compliance'")
            assert len(facts) == 1
            summary = json.loads(facts[0]["body"])
            assert summary["id"] == str(answer.fact_id) and summary["event"] == "EventDeliverySkippedEvent"
            assert "actor" not in summary and "fields" not in summary
        resume.set()
        await asyncio.wait_for(finished.wait(), 2)
        assert seen == [first["id"]]
        assert (
            await db.fetchval(
                "SELECT acknowledged_mark FROM event_queue_heads h JOIN event_queues q ON q.id=h.event_queue_id WHERE q.subscriber_key='io.test.reader'"
            )
            == 2
        )
        assert await db.fetchval(
            "SELECT resolved_at IS NULL FROM event_deliveries WHERE event_acceptance_id=$1", second["id"]
        )
        assert await db.fetchval("SELECT count(*) FROM event_skips") == 1
    finally:
        resume.set()
        await db.close()
