"""Two independent administrative decisions and writer/queue recovery."""

import asyncio
import json
import subprocess
import sys
from uuid import UUID, uuid4

import httpx
from maxitor.core.extension_api.delivery import SkipParams
from maxitor.core.plugins.storage.plugins_storage import PluginsStorage
from maxitor_plugin_sdk.events.sender import Sender
from worker_fixture import Worker, queued

from .controls import HERE, Clock
from .installation import ROOT
from .scenario import fresh, host, registry


async def intervention(db, conn, rows):
    resources = {}

    async def offline(request):
        raise httpx.ReadError("offline")

    async with host.service(
        db,
        resources=resources,
        MAXITOR_EVENTS_QUEUE_ALERT_DEPTH=2,
        MAXITOR_EVENTS_ATTEMPT_ALERT_COUNT=1,
        MAXITOR_EVENTS_QUEUE_ALERT_SECONDS=1,
    ):
        intake = resources["intake"]
        clock = Clock()
        assert (await Worker(db, offline).step(clock.now)).status == "retry"
        await asyncio.sleep(1.05)
        head = (await intake.status(UUID(host.ORG))).queues[0]
        assert {"depth", "age", "attempts"} <= set(head.alarms)
        assert not (await intake.status(UUID(host.BIRCH))).queues
        assert (await intake.status(None)).queues[0].event_id == head.event_id
        assert "Coffee" not in head.model_dump_json()
        await registry.grant(conn)
        store = PluginsStorage(connection_params=db["app"])
        await store.open()
        try:
            param = SkipParams(
                organization=host.ORG, subscriber="io.test.reader", position=1, event_id=rows[0]["id"], actor=uuid4()
            )
            async with store.event_period(host.ORG):
                assert not (await intake.skip(param.model_copy(update={"event_id": uuid4()}), store)).skipped
                first = await intake.skip(param, store)
                assert first.skipped and await intake.skip(param, store) == first
                stale = await intake.skip_failed(
                    store,
                    organization=param.organization,
                    subscriber=param.subscriber,
                    actor=uuid4(),
                    event_id=param.event_id,
                    position=1,
                )
                assert not stale.skipped and not stale.fact_id
        finally:
            await store.close()
        assert await conn.fetchval("SELECT count(*) FROM event_skips") == 1
        facts = await conn.fetch("SELECT body FROM event_deliveries WHERE channel_code='compliance'")
        assert len(facts) == 1
        summary = json.loads(facts[0]["body"])
        assert summary["event"] == "EventDeliverySkippedEvent" and summary["id"] == str(first.fact_id)
        assert "actor" not in summary and "fields" not in summary
        next_head = next(q for q in (await intake.status(UUID(host.ORG))).queues if q.subscriber == param.subscriber)
        assert next_head.position == 2 and next_head.attempts == 0
        assert "depth" not in next_head.alarms and "attempts" not in next_head.alarms
        return dict(
            blocked=rows[0]["id"],
            alarms=head.alarms,
            compliance=str(first.fact_id),
            resumed=rows[1]["id"],
            stale=False,
            skips=1,
        )


async def refusals(db, conn):
    resources = {}
    async with host.service(db, resources=resources, MAXITOR_EVENTS_PENDING_ALERT_BYTES=32) as client:
        intake = resources["intake"]
        rows = [host.fact() for _ in range(3)]
        rows[1]["organization_id"] = str(uuid4())
        sender = Sender("notes", client)
        for row in rows:
            sender.submit(row)
        assert await sender.step() == 0 and not sender.pending and sender.health.counts["refused"] == 1
        decisions = await conn.fetch("SELECT id::text,reason,record FROM event_submissions ORDER BY position")
        assert [x["reason"] for x in decisions] == [None, "unknown_organization", None]
        assert not any(x["record"] for x in decisions)
        rejected = (await intake.status(None)).refusals
        assert str(rejected[0].event_id) == rows[1]["id"]
        assert not (await intake.status(UUID(host.ORG))).refusals
        retry = [host.fact() for _ in range(3)]
        for row in retry:
            sender.submit(row)
        await conn.execute("ALTER TABLE plugin_event_subscriptions RENAME TO interrupted")
        try:
            assert await sender.step() > 0 and sender.pending == 3
        finally:
            await conn.execute("ALTER TABLE interrupted RENAME TO plugin_event_subscriptions")
        assert await sender.step() == 0 and sender.pending == 0
        sample = dict(
            pending_bytes=32,
            oldest_pending_at="2026-01-01T00:00:00Z",
            failures=1,
            limit_refusals=1,
            refusals=1,
            error="refused",
        )
        assert (await client.health(sample)).is_success
        await conn.execute("UPDATE event_writer_statuses SET reported_at=now()-interval '2 minutes'")
        alarms = (await intake.status(None)).writers[0].alarms
        assert {"pending_bytes", "stale", "refused"} <= set(alarms)
        assert (await client.health(dict(sample, pending_bytes=0, oldest_pending_at=None, error=None))).is_success
        assert not (await intake.status(None)).writers[0].alarms
        expected = [r["id"] for r in rows + retry]
        actual = await conn.fetch("SELECT id::text FROM event_submissions ORDER BY position")
        assert [r[0] for r in actual] == expected
        return dict(
            expected=expected, actual=[r[0] for r in actual], refused=rows[1]["id"], alarms=alarms, recovered=True
        )


async def exercise(root, state):
    async with fresh(root, state, "operations") as (db, conn, _):
        report = await refusals(db, conn)
        rows = await queued(db, conn, "ManualSkip", count=2)
        return dict(writer=report, subscriber=await intervention(db, conn, rows))


def check(root, state):
    report = asyncio.run(exercise(root, state))
    test = (
        str(HERE.parent / "test_event_operations.py") + "::test_live_scopes_follow_and_stale_administrator_confirmation"
    )
    subprocess.run([sys.executable, "-m", "pytest", "-c", "pyproject.toml", "-q", test], cwd=ROOT, check=True)
    return report
