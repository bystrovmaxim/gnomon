"""Worker service authentication across the actual web adapter and extension."""

import hashlib
import json
import secrets
from datetime import UTC, datetime
from uuid import uuid4

import httpx
import pytest
from events_host import ORG, WRITER, service
from fixtures_events import BEGIN, grant, install, observer, offered, publish, subscribe
from maxitor.core.extension_api.delivery import TargetResult
from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID
from worker_fixture import Worker

GENERATION = "a" * 32


async def test_worker_resolves_the_current_backend_and_grant(database):
    db = await observer(database)
    key = secrets.token_hex(24)
    digest = hashlib.sha256(key.encode()).hexdigest()
    try:
        _, release = await install(db, "io.test.reader")
        await subscribe(db, release, "Added")
        lineage = await grant(db)
        body = dict(
            organization=ORG,
            subscriber="io.test.reader",
            since=BEGIN.isoformat(),
            grant=None,
            writer=WRITER,
            event="Added",
            channel="business",
            level="info",
            kind="named",
            written_at=datetime.now(UTC).isoformat(),
        )
        async with service(database) as ordinary:
            assert (await ordinary.delivery(GENERATION, body)).status_code in (401, 403)
        async with service(database, credentials={"worker": digest}, service_key=key) as client:
            assert (await client.delivery("b" * 32)).status_code == 503
            assert (await client.delivery(GENERATION)).json()["status"] == "ready"
            assert (await client.delivery(GENERATION, body)).json()["status"] == "offline"
            for port in (3100, 3200):
                await db.execute("DELETE FROM plugin_process")
                await db.execute(
                    "INSERT INTO plugin_process VALUES ($1,$2,'backend',$3)",
                    uuid4(),
                    release,
                    f"http://127.0.0.1:{port}",
                )
                reply = (await client.delivery(GENERATION, body)).json()
                assert reply["endpoint"] == f"http://127.0.0.1:{port}/p/reader/api/atlas/events/input"
                assert reply["token"] and reply["release"] == str(release)
            journal = {**body, "subscriber": JOURNAL_ID, "grant": str(lineage), "kind": "journal"}
            assert (await client.delivery(GENERATION, journal)).json()["status"] == "offline"
            await db.execute("UPDATE organization_journal_grants SET ended_at=now()")
            assert (await client.delivery(GENERATION, journal)).json()["status"] == "ended"
            await db.execute("UPDATE event_service_keys SET revoked_at=now()")
            assert (await client.delivery(GENERATION, body)).status_code in (401, 403)
    finally:
        await db.close()


@pytest.mark.parametrize("database", ["gap"], indirect=True)
async def test_missed_disablement_and_removal_before_dispatch(database):
    db = await observer(database)
    key = secrets.token_hex(24)
    seen = []

    async def receive(request):
        event = json.loads(request.content)
        seen.append(event["id"])
        return httpx.Response(200, json={"received": True, "id": event["id"]})

    try:
        await publish(db, "Saved")
        existing, version = await install(db, "io.test.reader")
        removed, other = await install(db, "io.test.gone")
        for active in (version, other):
            await subscribe(db, active, "Saved")
            await db.execute(
                "INSERT INTO plugin_process VALUES ($1,$2,'backend','http://127.0.0.1:8220')", uuid4(), active
            )
        async with service(database) as plugin:
            original = offered("Saved", written_at=BEGIN.isoformat())
            assert (await plugin.submit([original])).status_code == 200
            assert await db.fetchval("SELECT count(*) FROM event_deliveries") == 2
            await db.execute("UPDATE organization_plugin SET state='removed' WHERE id=$1", removed)
            await db.execute("UPDATE organization_plugin_versions SET valid_to_at='2025-02-01' WHERE id=$1", existing)
            await db.execute(
                "INSERT INTO organization_plugin_versions VALUES ($1,$2,$3,'enabled','2025-03-01',NULL)",
                existing,
                ORG,
                version,
            )
            fresh = offered("Saved")
            assert (await plugin.submit([fresh])).status_code == 200
            assert await db.fetchval("SELECT count(*) FROM event_deliveries") == 3
        async with service(
            database, credentials={"worker": hashlib.sha256(key.encode()).hexdigest()}, service_key=key
        ) as client:

            async def resolve(target):
                return TargetResult.model_validate(
                    (await client.delivery(GENERATION, target.model_dump(mode="json"))).json()
                )

            worker = Worker(database, receive, resolve=resolve)
            for _ in range(3):
                await worker.step()
            assert (await worker.step()).status == "idle"
        assert seen == [fresh["id"]]
        assert await db.fetchval("SELECT count(*) FROM event_deliveries WHERE resolution_code='ineligible'") == 2
    finally:
        await db.close()


@pytest.mark.parametrize("database", ["optional"], indirect=True)
async def test_optional_delivery_checks_exact_scope_on_each_side_of_a_send(database):
    from fixtures_events import TEN, period

    db = await observer(database)
    key = secrets.token_hex(24)
    try:
        await publish(db, "Added")
        installation, release = await install(db, "io.test.reader", optional=True)
        await subscribe(db, release, "Added")
        await subscribe(db, release, "any", ordinal=1)
        origin = await period(db, installation, "Added")
        await period(db, installation, "Added", full=True)
        await db.execute(
            "INSERT INTO plugin_process VALUES ($1,$2,'backend','http://127.0.0.1:8070')", uuid4(), release
        )
        payload = dict(organization=ORG, subscriber="io.test.reader", since=BEGIN.isoformat(), grant=None,
                       writer=WRITER, event="Added", channel="business", level="info", kind="named",
                       written_at=TEN.isoformat(), optional_period_id=str(origin))
        async with service(database, credentials={"worker": hashlib.sha256(key.encode()).hexdigest()}, service_key=key) as client:
            async def resolve(**change):
                reply = await client.delivery(GENERATION, {**payload, **change})
                assert reply.status_code == 200, reply.text
                return reply.json()

            first = await resolve()
            assert first["status"] == "ready" and first["token"]
            assert str(origin) not in str(first)
            settled = await resolve(settlement=True)
            assert settled["status"] == "ready" and not settled.get("token")
            for patch in (dict(optional_period_id=None), dict(optional_period_id=str(uuid4())), dict(kind="any"),
                          dict(event="Deleted"), dict(level="warning"), dict(written_at=BEGIN.isoformat())):
                assert (await resolve(**patch))["status"] == "incompatible"
            await db.execute("UPDATE plugin_event_periods SET revoked_at=now(),ended_at=now() WHERE id=$1", origin)
            assert (await resolve(settlement=True))["status"] == "revoked"
            assert (await resolve(level="critical"))["status"] == "incompatible"
            await db.execute("UPDATE organization_plugin SET state='disabled' WHERE id=$1", installation)
            assert (await resolve(optional_period_id=None))["status"] == "incompatible"
            await db.execute("UPDATE plugin_event_periods SET reconciled_at=now() WHERE id=$1", origin)
            assert (await resolve(optional_period_id=None))["status"] == "ended"
    finally:
        await db.close()
