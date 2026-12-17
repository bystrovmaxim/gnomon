"""Only closed, resolved UTC partitions can be retired."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from events_host import ORG, service
from fixtures_events import BEGIN, grant, observer, offered, publish
from maxitor.core.extension_api.delivery import EndPeriodParams, PendingParams
from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID
from worker_fixture import Worker, queued


async def test_ended_period_retention_and_permanent_id(database):
    from maxitor.core.extension_api.delivery import TargetResult
    from maxitor_events.actions.maintain_partitions_action import MaintainParams, MaintainPartitionsAction

    db = await observer(database)

    async def ended(params):
        return TargetResult(status="ended")

    async def forbidden(request):
        pytest.fail("ended subscriber was called")

    try:
        rows = await queued(database, db, "ExpiredEvent")
        worker = Worker(database, forbidden, resolve=ended)
        now = datetime.now(UTC)

        async def maintain(days, keep):
            return await worker.run(
                MaintainPartitionsAction, MaintainParams(today=now.date() + timedelta(days=days), keep_days=keep)
            )

        assert (await maintain(1, 0)).removed == 0
        assert (await worker.step(now)).status == "ineligible"
        assert await db.fetchval("SELECT count(*) FROM event_deliveries WHERE resolution_code='ineligible'") == 3
        assert (await maintain(0, 0)).removed == 0
        assert (await maintain(1, 7)).removed == 0
        assert (await maintain(1, 0)).removed == 1
        async with service(database) as client:
            assert (await client.submit(rows)).status_code == 200
        assert await db.fetchval("SELECT count(*) FROM event_deliveries") == 0
        assert await db.fetchval("SELECT count(*) FROM event_acceptances") == 3
    finally:
        await db.close()


@pytest.mark.parametrize("database", ["journal"], indirect=True)
async def test_pending_journal_needs_continuing_approval_and_closes_only_once(database):
    db = await observer(database)
    resources = {}
    try:
        await publish(db, "Summary")
        generation = await grant(db)
        async with service(database, resources=resources) as client:
            assert (await client.submit([offered("Summary")])).status_code == 200
            intake = resources["intake"]
            pending = PendingParams(organization=ORG, subscriber=JOURNAL_ID, rules=(), grant=generation, journal=True)
            assert not (await intake.pending(pending)).blocked
            for invalid in ({"grant": None}, {"grant": uuid4()}, {"journal": False}):
                assert (await intake.pending(pending.model_copy(update=invalid))).blocked == {"Summary": 1}
            ended = EndPeriodParams(organization=ORG, subscriber=JOURNAL_ID, since=BEGIN, grant=generation)
            assert not (await intake.reconcile(ended.model_copy(update={"grant": uuid4()}))).resolved
            await db.execute("UPDATE organization_journal_grants SET ended_at=now()")
            assert (await intake.reconcile(ended)).resolved == 1
            assert not (await intake.reconcile(ended)).resolved
            assert await db.fetchval("SELECT acknowledged_mark FROM event_queue_heads") == 2
    finally:
        await db.close()
