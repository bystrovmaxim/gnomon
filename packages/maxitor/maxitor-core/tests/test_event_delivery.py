"""Two simultaneous receivers in Atlas and Birch. First replies disappear after commit."""

import asyncio
import hashlib
import secrets
import sqlite3
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import UUID, uuid4

import httpx
import pytest
from maxitor.core.extension_api.delivery import TargetResult
from maxitor_plugin_sdk.events.handled_events import receive
from maxitor_plugin_sdk.events.handled_events_storage import HandledEventsStorage
from maxitor_plugin_sdk.events.received_event import ReceivedEvent
from maxitor_plugin_sdk.events.receiver_auth_coordinator import ReceiverAuthCoordinator

from tests.events_host.fixtures import (
    BEGIN,
    BIRCH,
    ORG,
    Message,
    Worker,
    install,
    observer,
    offered,
    period,
    publish,
    service,
    subscribe,
)
from tests.events_host.fixtures import database as database
from tests.events_host.fixtures import packaged as packaged

GENERATION = "a" * 32


async def test_four_queues_commit_once_across_restarts(database, tmp_path):
    db = await observer(database)
    key = secrets.token_hex(24)
    versions = {}
    resources = {}
    lost = set()
    sqlite = tmp_path / "private.sqlite"
    with sqlite3.connect(sqlite) as conn:
        conn.execute(
            "CREATE TABLE effects(org text,position integer,id text, PRIMARY KEY(org,id),UNIQUE(org,position))"
        )

    async def keys():
        return resources["tokens"].jwks()

    async def identity(code):
        return UUID({"atlas": ORG, "birch": BIRCH}[code])

    async def deliver(request):
        _, _, name, _, code, *_ = request.url.path.split("/")
        auth = ReceiverAuthCoordinator(
            "io.test." + name, str(versions[name]), GENERATION, "/events/input", keys, identity
        )
        context = await auth.process(SimpleNamespace(headers=request.headers, path_params={"organization": code}))
        assert context is not None
        event = ReceivedEvent[Message].model_validate_json(request.content)
        org = await identity(code)
        if name == "reader":
            storage = HandledEventsStorage(connection_params=database["app"])
            await storage.open()

            async def effect():
                await storage._execute("INSERT INTO effects VALUES($1,$2)", (org, event.position))

            try:
                result = await receive(storage, org, event, effect)
                reply = result.model_dump(mode="json")
            finally:
                await storage.close()
        else:
            with sqlite3.connect(sqlite) as private:
                private.execute(
                    "INSERT INTO effects VALUES(?,?,?) ON CONFLICT(org,id) DO NOTHING",
                    (code, event.position, str(event.id)),
                )
            reply = {"id": str(event.id), "received": True}
        if code == "atlas" and name not in lost:
            lost.add(name)
            raise httpx.ReadError("reply lost")
        return httpx.Response(200, json=reply)

    try:
        await db.execute("""CREATE TABLE event_receipt_marks(organization_id uuid,id uuid,saved_mark bigint,
            created_at timestamptz,updated_at timestamptz,PRIMARY KEY(organization_id,id));
            CREATE TABLE handled_events(organization_id uuid,id uuid,queue_position bigint,created_at timestamptz,
            updated_at timestamptz,PRIMARY KEY(organization_id,id),UNIQUE(organization_id,queue_position));
            CREATE TABLE effects(org uuid,position int);
            ALTER TABLE event_receipt_marks OWNER TO app;
            ALTER TABLE handled_events OWNER TO app;
            ALTER TABLE effects OWNER TO app;""")
        await publish(db, "Added")
        for name in ("reader", "private"):
            _, version = await install(db, "io.test." + name)
            versions[name] = version
            await subscribe(db, version, "Added")
            await db.execute("UPDATE plugin SET name=$1 WHERE passport_id=$2", name, "io.test." + name)
            pair = uuid4()
            await db.execute("INSERT INTO organization_plugin VALUES ($1,$2,$3,'enabled')", pair, BIRCH, version)
            await db.execute(
                "INSERT INTO organization_plugin_versions VALUES ($1,$2,$3,'enabled',$4,NULL)",
                pair,
                BIRCH,
                version,
                BEGIN,
            )
            await db.execute(
                "INSERT INTO plugin_process VALUES ($1,$2,'backend','http://127.0.0.1:8040')", uuid4(), version
            )
        async with service(database) as plugin:
            rows = [offered("Added", organization_id=org) for _ in range(3) for org in (ORG, BIRCH)]
            assert (await plugin.submit(rows)).status_code == 200
        assert await db.fetchval("SELECT count(*) FROM event_deliveries") == 12
        async with service(
            database,
            credentials={"worker": hashlib.sha256(key.encode()).hexdigest()},
            service_key=key,
            resources=resources,
        ) as core:

            async def resolve(target):
                reply = await core.delivery(GENERATION, target.model_dump(mode="json"))
                reply.raise_for_status()
                return TargetResult.model_validate(reply.json())

            first = Worker(database, deliver, resolve=resolve)
            now = datetime.now(UTC) + timedelta(minutes=1)
            for _ in range(8):
                await first.step(now)
            assert lost == {"reader", "private"}
            assert (await first.step(now)).status == "idle"
            assert await db.fetchval("SELECT count(*) FROM event_deliveries WHERE resolved_at IS NULL") == 6
            assert await db.fetchval("SELECT count(*) FROM effects WHERE org=$1", BIRCH) == 3
            workers = [Worker(database, deliver, resolve=resolve) for _ in range(2)]
            for _ in range(6):
                await asyncio.gather(*(w.step(now + timedelta(days=8)) for w in workers))
        assert await db.fetchval("SELECT count(*) FROM event_deliveries WHERE resolved_at IS NULL") == 0
        for code, org in (("atlas", ORG), ("birch", BIRCH)):
            assert await db.fetchval("SELECT array_agg(position ORDER BY position) FROM effects WHERE org=$1", org) == [
                1,
                2,
                3,
            ]
            assert await db.fetchval(
                "SELECT array_agg(queue_position) FROM handled_events WHERE organization_id=$1", org
            ) == [3]
            with sqlite3.connect(sqlite) as private:
                assert list(private.execute("SELECT position FROM effects WHERE org=? ORDER BY rowid", (code,))) == [
                    (1,),
                    (2,),
                    (3,),
                ]
    finally:
        await db.close()


@pytest.mark.parametrize("database", ["crash-recovery"], indirect=True)
async def test_selective_loss_retires_only_its_original_positions_after_two_crashes(database, monkeypatch):
    from maxitor.core.extensions.event_intake import EventIntakeController, IntakeUnavailableError

    db = await observer(database)
    try:
        await publish(db, "Changed")
        subscriber, release = await install(db, "io.test.subscriber", optional=True)
        await subscribe(db, release, "Changed")
        await subscribe(db, release, "any", ordinal=1, writer="core")
        loss = await period(db, subscriber, "Changed")
        async with service(database) as publisher:
            assert (await publisher.submit([offered("Changed") for _ in range(3)])).status_code == 200
        web = secrets.token_hex(24)
        async with service(database, credentials={"web": hashlib.sha256(web.encode()).hexdigest()}, service_key=web) as core:
            records = [offered("InvitationAcceptedEvent", fields=dict(
                organization_id=ORG, invitation_id=str(uuid4()), user_id=str(uuid4()), account_id=str(uuid4()), is_admin=False
            )) for _ in range(2)]
            assert (await core.submit(records)).status_code == 200
        assert await db.fetchval("SELECT count(*) FROM event_deliveries") == 5
        await db.execute("UPDATE plugin_event_periods SET revoked_at=now(),ended_at=now() WHERE id=$1", loss)

        real = EventIntakeController.reconcile
        committed = asyncio.Event()
        async def lose_reply(self, request):
            assert request.periods == (loss,)
            await real(self, request)
            committed.set()
            raise IntakeUnavailableError("events_unavailable")

        with monkeypatch.context() as fault:
            fault.setattr(EventIntakeController, "reconcile", lose_reply)
            async with service(database):
                await asyncio.wait_for(committed.wait(), 4)
                assert not await db.fetchval("SELECT reconciled_at FROM plugin_event_periods WHERE id=$1", loss)
                assert await db.fetchval("SELECT acknowledged_mark FROM event_queue_heads") == 4
        async with service(database):
            assert await db.fetchval("SELECT reconciled_at FROM plugin_event_periods WHERE id=$1", loss)
            codes = await db.fetch("SELECT resolution_code FROM event_deliveries ORDER BY position")
            assert [row[0] for row in codes] == ["revoked"] * 3 + [None, None]
            assert await db.fetchval("SELECT count(*) FROM event_skips") == 0
    finally:
        await db.close()
