"""Test the real service and its private PostgreSQL role."""

import asyncio
import json
from contextlib import asynccontextmanager
from uuid import uuid4

import asyncpg
import pytest
from events_host import ORG, fact, service
from fixtures_events import TEN, copies, install, observer, offered, period, publish, subscribe
from maxitor.core.extension_api.delivery import LIFECYCLE_LOCK
from maxitor.core.plugins.storage.plugins_storage import PluginsStorage
from maxitor.core.storage.organization_lifecycle_guard import lifecycle_lock


@pytest.mark.parametrize("commit", [True, False])
async def test_transition_before_intake_controls_even_an_empty_decision(database, monkeypatch, commit):
    db = await observer(database)
    event = "WithdrawnEvent" if commit else "RolledBackEvent"
    try:
        await publish(db, event)
        item, release = await install(db, "io.test." + event.lower(), optional=True)
        await subscribe(db, release, event)
        first = await period(db, item, event)
        original = PluginsStorage.event_period
        row = offered(event)
        expected = {"results": [{"id": row["id"], "status": "accepted"}]}

        @asynccontextmanager
        async def transition(store, org, *, activating=False):
            transaction = db.transaction()
            await transaction.start()
            await lifecycle_lock(db, org, exclusive=True)
            await db.execute("UPDATE plugin_event_periods SET ended_at=$2,updated_at=$2 WHERE id=$1",
                             first, TEN.replace(minute=10))
            if commit:
                await transaction.commit()
            else:
                await transaction.rollback()
            async with original(store, org, activating=activating):
                yield

        with monkeypatch.context() as patch:
            patch.setattr(PluginsStorage, "event_period", transition)
            async with service(database) as client:
                assert (await client.submit([row])).json() == expected
        if commit:
            await period(db, item, event, TEN.replace(minute=20))
        async with service(database) as client:
            assert (await client.submit([{**row, "fields": {"title": "Different"}}])).json() == expected
        assert [r["optional_period_id"] for r in await copies(db, row)] == ([] if commit else [first])
        assert await db.fetchval("SELECT count(*) FROM event_acceptances WHERE id=$1", row["id"]) == 1
    finally:
        await db.close()


async def test_allocation_holds_the_guard_until_commit_and_one_identity_wins(database, monkeypatch):
    from maxitor_events.storage.events_storage import EventsStorage

    db = await observer(database)
    try:
        event = "GuardedEvent"
        await publish(db, event)
        item, release = await install(db, "io.test.guarded", optional=True)
        await subscribe(db, release, event)
        active = await period(db, item, event)
        row = offered(event)
        changed = {**row, "fields": {"title": "Changed"}}
        expected = {"results": [{"id": row["id"], "status": "accepted"}]}
        contenders = asyncio.Barrier(2)
        lock = EventsStorage.lock_submission
        original = EventsStorage.enqueue
        attempts = []

        async def contend(store, identity):
            # Both requests have inspected the undecided identity before either one can reserve it.
            await asyncio.wait_for(contenders.wait(), 5)
            return await lock(store, identity)

        async def before_commit(store, deliveries):
            await original(store, deliveries)
            attempts.append(await db.fetchval(
                "SELECT pg_try_advisory_xact_lock($1,hashtext($2::text::uuid::text))", LIFECYCLE_LOCK, ORG
            ))
            assert not await copies(db, row)

        monkeypatch.setattr(EventsStorage, "lock_submission", contend)
        monkeypatch.setattr(EventsStorage, "enqueue", before_commit)
        async with service(database) as client:
            replies = await asyncio.gather(client.submit([row]), client.submit([changed]))
            assert [reply.json() for reply in replies] == [expected, expected]
            assert attempts == [False]
            async with db.transaction():
                await lifecycle_lock(db, ORG, exclusive=True)
                (saved,) = await copies(db, row)
                assert saved["optional_period_id"] == active and saved["position"] == 1
                assert json.loads(saved["body"])["fields"]["title"] in ("Coffee", "Changed")
            assert (await client.submit([{**row, "fields": {"title": "Third"}}])).json() == expected
        assert await copies(db, row) == [saved]
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_private_queue_survives_lost_reply_and_service_restart(database):
    first, middle, last = fact(), {**fact(), "organization_id": str(uuid4())}, fact()
    rows = [first, middle, last]
    expected = {
        "results": [
            {"id": first["id"], "status": "accepted"},
            {"id": middle["id"], "status": "refused", "reason": "unknown_organization"},
            {"id": last["id"], "status": "accepted"},
        ]
    }
    async with service(database) as client:
        result = await client.submit(rows)
        assert result.status_code == 200, result.text
        assert result.json() == expected
    async with service(database) as client:
        replies = await asyncio.gather(client.submit(rows), client.submit(rows))
        assert all(reply.json() == expected for reply in replies)
    observer = await asyncpg.connect(database["postgres"])
    try:
        data = await observer.fetch(
            "SELECT id, record, reason FROM ext_events.event_submissions WHERE id=ANY($1::uuid[]) ORDER BY position",
            [r["id"] for r in rows],
        )
        assert [str(row["id"]) for row in data] == [r["id"] for r in rows]
        assert data[1]["record"] is None and data[1]["reason"] == "unknown_organization"
        assert all(item["record"] is None for item in data)
        assert not await observer.fetchval("SELECT has_table_privilege('app','ext_events.event_submissions','INSERT')")
        assert not await observer.fetchval("SELECT has_table_privilege('app','ext_events.event_submissions','SELECT')")
    finally:
        await observer.close()


@pytest.mark.asyncio
async def test_first_submission_race_and_an_altered_replay(database):
    row = fact()
    expected = {"results": [{"id": row["id"], "status": "accepted"}]}
    async with service(database) as client:
        replies = await asyncio.gather(*(client.submit([row]) for _ in range(4)))
        assert all(reply.json() == expected for reply in replies)
        replay = await client.submit([{**row, "organization_id": str(uuid4())}])
        assert replay.json() == expected
    observer = await asyncpg.connect(database["postgres"])
    try:
        saved = await observer.fetch("SELECT record, reason FROM ext_events.event_submissions WHERE id=$1", row["id"])
        assert len(saved) == 1 and tuple(saved[0]) == (None, None)
    finally:
        await observer.close()


@pytest.mark.asyncio
async def test_failed_commit_returns_no_receipt_and_allows_retry(database):
    row = offered("RetriedEvent")
    admin = await observer(database)
    try:
        await publish(admin, row["event"])
        for key, optional in (("io.test.required", False), ("io.test.optional", True)):
            item, release = await install(admin, key, optional=optional)
            await subscribe(admin, release, row["event"])
            if optional:
                active = await period(admin, item, row["event"])
        await admin.execute("""
            CREATE FUNCTION ext_events.fail_commit() RETURNS trigger LANGUAGE plpgsql AS
            $$ BEGIN RAISE EXCEPTION 'private failure'; END $$;
            CREATE CONSTRAINT TRIGGER test_failure AFTER INSERT ON ext_events.event_submissions
            DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION ext_events.fail_commit();
        """)
        async with service(database) as client:
            try:
                reply = await client.submit([row])
                assert reply.status_code == 503 and "private failure" not in reply.text
                assert not await admin.fetchval("SELECT 1 FROM ext_events.event_submissions WHERE id=$1", row["id"])
                assert not await copies(admin, row)
                assert not await admin.fetchval("SELECT 1 FROM event_acceptances WHERE id=$1", row["id"])
            finally:
                await admin.execute("DROP TRIGGER test_failure ON ext_events.event_submissions")
            reply = await client.submit([row])
            assert reply.json() == {"results": [{"id": row["id"], "status": "accepted"}]}
            assert await admin.fetchval("SELECT count(*) FROM ext_events.event_submissions WHERE id=$1", row["id"]) == 1
            assert [(d["position"], d["optional_period_id"]) for d in await copies(admin, row)] == [
                (1, active), (1, None),
            ]
    finally:
        await admin.close()


@pytest.mark.asyncio
async def test_another_writer_cannot_obtain_the_first_writers_receipt(database):
    row = fact()
    async with service(database) as original:
        response = await original.submit([row])
        assert response.json()["results"][0]["status"] == "accepted"

    admin = await asyncpg.connect(database["postgres"])
    try:
        await admin.execute("UPDATE app.plugin SET passport_id = 'io.test.other' WHERE passport_id='io.test.notes'")
        async with service(database) as other:
            reply = await other.submit([row])
            assert reply.json() == {"results": [{"id": row["id"], "status": "refused", "reason": "identity_conflict"}]}
        saved = await admin.fetchrow(
            "SELECT writer_key, reason FROM ext_events.event_submissions WHERE id=$1", row["id"]
        )
        assert tuple(saved) == ("io.test.notes", None)
    finally:
        await admin.execute("UPDATE app.plugin SET passport_id = 'io.test.notes' WHERE passport_id='io.test.other'")
        await admin.close()
