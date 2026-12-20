"""Guard the cost of the verified handoff without relying on wall-clock timings."""

import asyncio
import hashlib
import json
import secrets

import asyncpg
import httpx
import pytest
from events_host import fact, service
from fixtures_events import copies, grant, install, observer, offered, period, publish, subscribe


@pytest.mark.asyncio
async def test_routing_uses_the_active_catalog_but_reads_the_current_grant(database, monkeypatch):
    from maxitor_plugin_sdk import core_target

    connection = await observer(database)
    key = secrets.token_hex(24)
    resources = {}
    credentials = {"web": hashlib.sha256(key.encode()).hexdigest()}
    try:
        async with service(database, service_key=key, credentials=credentials, resources=resources) as client:

            def unexpected_lookup(_):
                raise AssertionError("Read the active catalog instead of reopening the distribution")

            monkeypatch.setattr(core_target, "_installed_root", unexpected_lookup)
            before, active, after = [dict(fact(), event="PluginEnabledEvent") for _ in range(3)]

            async def submit(row):
                response = await client.submit([row])
                assert response.status_code == 200 and response.json()["results"] == [
                    {"id": row["id"], "status": "accepted"}
                ]
                return await copies(connection, row)

            assert not await submit(before)
            await grant(connection)
            assert len(await submit(active)) == 1
            await connection.execute("UPDATE organization_journal_grants SET ended_at=clock_timestamp()")
            assert not await submit(after)
            assert resources["intake"].core_event("PluginEnabledEvent")
            with pytest.raises(ValueError, match="catalog unavailable"):
                resources["intake"].core_event("PluginEnabledEvent", release="wrong-release")
        assert resources["intake"].core_event("PluginEnabledEvent") is None
    finally:
        await connection.close()


@pytest.mark.asyncio
@pytest.mark.parametrize(("database", "optional"), [("required", False), ("optional", True)], indirect=["database"])
async def test_queue_writes_take_the_same_trips_for_one_or_many_receivers(database, monkeypatch, optional):
    from maxitor_events.storage.events_storage import EventsStorage

    conn = await observer(database)
    calls = []
    periods = {}

    def count(method):
        async def observe(self, query, *args, **kwargs):
            calls.append(method.__name__)
            return await method(self, query, *args, **kwargs)

        return observe

    for name in ("_fetch", "_fetchrow", "_fetchval", "_execute"):
        monkeypatch.setattr(EventsStorage, name, count(getattr(EventsStorage, name)))
    try:
        event = "InvoiceCreated"
        await publish(conn, event)

        async def receiver(index):
            key = f"io.test.invoice{index}"
            item, version = await install(conn, key, optional=optional)
            await subscribe(conn, version, event)
            periods[key] = await period(conn, item, event) if optional else None

        await receiver(0)
        async with service(database) as client:

            async def submit():
                row = offered(event)
                calls.clear()
                result = await client.submit([row])
                assert result.json()["results"] == [{"id": row["id"], "status": "accepted"}]
                deliveries = await copies(conn, row)
                assert {d["subscriber_key"]: d["optional_period_id"] for d in deliveries} == periods
                return len(calls), deliveries

            cost, first = await submit()
            assert len(first) == 1 and first[0]["position"] == 1
            for i in (3, 1, 4, 2):
                await receiver(i)
            more, second = await submit()
            assert [r["position"] for r in second] == [2, 1, 1, 1, 1]
            assert 0 < more == cost <= 9
            last, third = await submit()
            assert [r["position"] for r in third] == [3, 2, 2, 2, 2]
            assert last == cost
    finally:
        await conn.close()


@pytest.mark.asyncio
async def test_load_fixture_borrows_existing_connections(database, monkeypatch):
    from worker_fixture import Worker

    from aoa.action_machine.resources.postgres import PostgresPool

    async def unexpected_connect(*args, **kwargs):
        raise AssertionError("unexpected unpooled connection")

    async def acknowledge(request):
        return httpx.Response(200, json={"id": json.loads(request.content)["id"], "received": True})

    conn = await observer(database)
    event = "PoolUsed"
    try:
        await publish(conn, event)
        _, version = await install(conn, "io.test.pool")
        await subscribe(conn, version, event)
    finally:
        await conn.close()
    async with (
        PostgresPool(database["app"], min_size=1, max_size=1) as core,
        PostgresPool(database["ext_events"], min_size=1, max_size=1) as deliveries,
        service(database, plugin_pool=core) as client,
    ):
        worker = Worker(database, acknowledge, pool=deliveries)
        monkeypatch.setattr(asyncpg, "connect", unexpected_connect)
        for _ in range(2):
            row = offered(event)
            result = await client.submit([row])
            assert result.json()["results"] == [{"id": row["id"], "status": "accepted"}]
            assert (await worker.step()).status == "delivered"


@pytest.mark.asyncio
async def test_concurrent_first_writes_preserve_the_same_order_for_overlapping_queues(database):
    conn = await observer(database)
    event = "InvoiceApproved"
    try:
        await publish(conn, event)
        for key in ("io.test.west", "io.test.east"):
            _, version = await install(conn, key)
            await subscribe(conn, version, event)
        rows = [offered(event) for _ in range(4)]
        async with service(database) as client:
            responses = await asyncio.gather(*(client.submit([row]) for row in rows))
            for row, response in zip(rows, responses, strict=True):
                assert response.json()["results"] == [{"id": row["id"], "status": "accepted"}]
        positions = []
        for row in rows:
            east, west = await copies(conn, row)
            assert east["position"] == west["position"]
            for item in (east, west):
                body = json.loads(item["body"])
                assert body["position"] == item["position"] and body["acknowledged_mark"] == 1
            positions.append(east["position"])
        assert sorted(positions) == [1, 2, 3, 4]
    finally:
        await conn.close()
