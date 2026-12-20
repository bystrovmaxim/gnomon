"""Count actual pooled driver calls and exercise the day boundary without a running worker."""

from datetime import UTC, datetime, timedelta
from hashlib import sha256
from uuid import uuid4

import pytest
from asyncpg.pool import PoolConnectionProxy
from events_host import ORG, VERSION, fact, service
from fixtures_events import copies, grant, install, observer, offered, publish, subscribe

from aoa.action_machine.resources.postgres import PostgresPool


@pytest.mark.asyncio
async def test_twenty_database_calls_for_one_new_core_event_with_both_receivers(database, monkeypatch):
    sql = []

    def count(method):
        async def traced(conn, statement, *args, **kwargs):
            sql.append(" ".join(statement.split()))
            return await method(conn, statement, *args, **kwargs)

        return traced

    db = await observer(database)
    try:
        await subscribe(db, VERSION, "any", writer="core")
        await grant(db)
        key = str(uuid4())
        auth = {"web": sha256(key.encode()).hexdigest()}
        async with (
            PostgresPool(database["app"], min_size=1, max_size=2) as pool,
            service(database, credentials=auth, service_key=key, plugin_pool=pool) as client,
        ):
            # Warm the service credential exactly as the capacity stand does before measuring the intake.
            assert (await client.submit([dict(fact(), event="PluginEnabledEvent")])).status_code == 200
            for name in ("execute", "fetch", "fetchrow", "fetchval"):
                monkeypatch.setattr(PoolConnectionProxy, name, count(getattr(PoolConnectionProxy, name)))
            for _ in range(2):
                row = offered(
                    "InvitationAcceptedEvent",
                    fields=dict(
                        organization_id=ORG,
                        invitation_id=str(uuid4()),
                        user_id=str(uuid4()),
                        account_id=str(uuid4()),
                        is_admin=False,
                    ),
                )
                sql.clear()
                result = await client.submit([row])
                assert result.json()["results"] == [{"id": row["id"], "status": "accepted"}]
                deliveries = await copies(db, row)
                assert len(deliveries) == 2
                assert all(d["optional_period_id"] is None for d in deliveries)
                assert {d["envelope_kind"] for d in deliveries} == {"any", "journal"}
                assert sql.count("BEGIN") == sql.count("COMMIT") == 3
                assert sql.count("SET LOCAL synchronous_commit = on") == 2
                assert sum("pg_advisory_xact_lock_shared" in stmt for stmt in sql) == 2
                assert len(sql) == 20, [s[:45] for s in sql]
                assert not any("pg_inherits" in stmt for stmt in sql)
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_replayed_ids_do_not_consume_the_remaining_batch_allowance(database, monkeypatch):
    from maxitor_events.actions import inspect_events_action

    instant = datetime.now(UTC)

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return instant

    monkeypatch.setattr(inspect_events_action, "datetime", Clock)
    db = await observer(database)
    try:
        async with service(database, MAXITOR_EVENTS_MAX_PER_SECOND=2) as client:
            await db.execute("DELETE FROM event_rate_windows")
            first, second, third = fact(), fact(), fact()
            assert (await client.submit([first])).status_code == 200
            assert (await client.submit([first, second, third])).status_code == 429
            assert not await db.fetchval("SELECT 1 FROM event_submissions WHERE id=$1", second["id"])
            response = await client.submit([first, second, second])
            assert response.status_code == 200
            assert [v["id"] for v in response.json()["results"]] == [first["id"], second["id"], second["id"]]
            assert (await client.submit([second, first])).status_code == 200
            assert await db.fetchval("SELECT accepted_count FROM event_rate_windows") == 2
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_first_submission_after_a_multiday_worker_outage_prepares_both_days(database, monkeypatch):
    from maxitor_events.actions import accept_events_action, inspect_events_action

    future = datetime.now(UTC) + timedelta(days=3)

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return future

    db = await observer(database)
    try:
        await publish(db, "CalendarUpdated")
        _, version = await install(db, "io.test.calendar")
        await subscribe(db, version, "CalendarUpdated")
        async with service(database) as client:
            for module in (accept_events_action, inspect_events_action):
                monkeypatch.setattr(module, "datetime", Clock)
            row = offered("CalendarUpdated")
            assert (await client.submit([row])).status_code == 200
            assert {d["accepted_day"] for d in await copies(db, row)} == {future.date()}
            for day in (future.date(), future.date() + timedelta(days=1)):
                assert await db.fetchval(
                    "SELECT 1 FROM pg_inherits WHERE inhparent='event_deliveries'::regclass AND inhrelid=to_regclass($1)",
                    f"event_deliveries_{day:%Y%m%d}",
                )

            # Advance the cached calendar with a replay. Lose the empty partition after that check.
            future += timedelta(days=1)
            assert (await client.submit([row])).status_code == 200
            partition = f"event_deliveries_{future:%Y%m%d}"
            assert not await db.fetchval(f"SELECT 1 FROM {partition}")
            await db.execute(f"DROP TABLE {partition}")
            retry = offered("CalendarUpdated")
            assert (await client.submit([retry])).status_code == 503
            assert not await db.fetchval("SELECT 1 FROM event_submissions WHERE id=$1", retry["id"])
            assert (await client.submit([retry])).status_code == 200
            assert (await client.submit([retry])).status_code == 200
            deliveries = await copies(db, retry)
            assert {d["accepted_day"] for d in deliveries} == {future.date()}
            assert [d["subscriber_key"] for d in deliveries] == [d["subscriber_key"] for d in await copies(db, row)]
    finally:
        await db.close()
