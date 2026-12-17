"""An operator can resolve only the displayed failing position, even with a lost reply."""

import asyncio
import json
from uuid import uuid4

import httpx
import pytest
from events_host import ORG
from fixtures_events import grant, observer
from maxitor.core.plugins.storage.plugins_storage import PluginsStorage
from worker_fixture import Worker, queued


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
