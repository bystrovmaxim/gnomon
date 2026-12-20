"""Check shared admission and transaction rollback independently of dispatch."""

import asyncio
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from events_host import BIRCH, fact, service
from fixtures_events import copies, install, observer, offered, publish, subscribe

from aoa.action_machine.exceptions.transaction_prohibited_error import TransactionProhibitedError
from aoa.action_machine.intents.entities import EntitiesIntentResolver


async def _assert_borrowed_connection(nested):
    for control in (nested.open, nested.begin, nested.commit, nested.rollback, nested.close):
        with pytest.raises(TransactionProhibitedError):
            await control()
    with pytest.raises(TransactionProhibitedError):
        async with nested:
            pytest.fail("borrowed connection became a transaction owner")
    for operation in ("durable", "acquire", "_fetch", "_execute", "_connection", "_pool"):
        assert not hasattr(nested, operation)


async def _append_uncommitted(owner, nested, queue, next_position):
    from maxitor_events.datamodel.events.event_queue import EventQueueCoreEntity
    from maxitor_events.datamodel.events.event_queue_head import EventQueueHeadCoreEntity

    (head,) = await nested.append_positions([queue])
    assert isinstance(head, EventQueueHeadCoreEntity) and head.acknowledged_mark == 1
    assert isinstance(head.event_queue.entity, EventQueueCoreEntity)
    assert head.event_queue.entity.next_position == next_position
    assert head.event_queue.id == queue.id
    assert (await owner.find_queue(queue.organization_id, queue.subscriber_key)).next_position == next_position


async def test_only_the_owner_controls_the_nested_queue_allocation(database):
    from maxitor_events.datamodel.events.event_queue import EventQueueCoreEntity
    from maxitor_events.datamodel.events.event_queue_head import EventQueueHeadCoreEntity
    from maxitor_events.storage.events_storage import EventsStorage
    from maxitor_events.storage.events_storage_wrapper import EventsStorageWrapper

    assert EventsStorage.get_wrapper_class() is EventsStorageWrapper
    assert EventsStorageWrapper.get_wrapper_class() is EventsStorageWrapper
    declared = EntitiesIntentResolver.resolve_entities(EventsStorage)
    assert EventQueueHeadCoreEntity in declared and EventQueueCoreEntity in declared
    assert EntitiesIntentResolver.resolve_entities(EventsStorageWrapper) == declared
    db = await observer(database)
    owner = EventsStorage(connection_params=database["ext_events"])
    await owner.open()
    try:
        first = owner.get_wrapper_class()(owner)
        second = first.get_wrapper_class()(first)
        for nested in (first, second):
            await _assert_borrowed_connection(nested)

        queue = EventQueueCoreEntity.partial(
            id=uuid4(), subscriber_key="io.test.nested", organization_id=uuid4(), created_at=datetime.now(UTC)
        )
        check = "SELECT next_position FROM event_queues WHERE id=$1"
        for commit in (False, True):
            try:
                async with owner.durable():
                    for next_position, nested in enumerate((first, second), start=2):
                        await _append_uncommitted(owner, nested, queue, next_position)
                        assert await db.fetchval(check, queue.id) is None
                    if not commit:
                        raise RuntimeError("owner rollback")
            except RuntimeError as exc:
                assert not commit and str(exc) == "owner rollback"
            assert await db.fetchval(check, queue.id) == (3 if commit else None)
    finally:
        await owner.close()
        await db.close()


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
async def test_atomic_copies_and_missing_partition(database, monkeypatch):
    from maxitor_events.storage.events_storage_wrapper import EventsStorageWrapper

    append = EventsStorageWrapper.append_positions
    allocations = []

    async def track_allocation(self, queues):
        allocations.append([queue.subscriber_key for queue in queues])
        return await append(self, queues)

    monkeypatch.setattr(EventsStorageWrapper, "append_positions", track_allocation)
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
            assert allocations == [["io.test.first", "io.test.second"]] * 2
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
