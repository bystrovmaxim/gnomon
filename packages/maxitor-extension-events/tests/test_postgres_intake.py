"""Test the real service and its private PostgreSQL role."""

import asyncio
from uuid import uuid4

import asyncpg
import pytest
from events_host import fact, service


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
    row = fact()
    admin = await asyncpg.connect(database["postgres"])
    try:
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
            finally:
                await admin.execute("DROP TRIGGER test_failure ON ext_events.event_submissions")
            reply = await client.submit([row])
            assert reply.json() == {"results": [{"id": row["id"], "status": "accepted"}]}
            assert await admin.fetchval("SELECT count(*) FROM ext_events.event_submissions WHERE id=$1", row["id"]) == 1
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
