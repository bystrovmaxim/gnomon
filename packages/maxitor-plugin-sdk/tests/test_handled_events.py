"""Use two independent connections and real transactions for the SDK receiver."""

import asyncio
import os
import secrets
import subprocess
import time
from uuid import uuid4

import asyncpg
import pytest
from maxitor_plugin_sdk.events.handled_events import receive
from maxitor_plugin_sdk.events.handled_events_storage import HandledEventsStorage
from maxitor_plugin_sdk.events.identity import identity
from maxitor_plugin_sdk.events.received_any_event import ReceivedAnyEvent
from maxitor_plugin_sdk.plugin_schema import PluginSchema, with_receipts


@pytest.fixture(scope="module")
def dsn():
    password = secrets.token_hex(18)
    cid = subprocess.check_output(
        [
            "docker",
            "run",
            "--detach",
            "--rm",
            "--tmpfs",
            "/var/lib/postgresql/data",
            "-p",
            "127.0.0.1::5432",
            "--env",
            "POSTGRES_PASSWORD",
            "postgres:16",
        ],
        env={**os.environ, "POSTGRES_PASSWORD": password},
        text=True,
    ).strip()
    try:
        for _ in range(100):
            if not subprocess.run(
                ["docker", "exec", cid, "pg_isready", "-h", "127.0.0.1", "-U", "postgres"], capture_output=True
            ).returncode:
                break
            time.sleep(0.2)
        address = subprocess.check_output(["docker", "port", cid, "5432/tcp"], text=True).strip()
        url = f"postgresql://postgres:{password}@{address}/postgres"
        setup = """
        CREATE TABLE event_receipt_marks(organization_id uuid,id uuid,saved_mark bigint NOT NULL,created_at timestamptz,updated_at timestamptz,PRIMARY KEY(organization_id,id));
        CREATE TABLE handled_events(organization_id uuid,id uuid,queue_position bigint NOT NULL,created_at timestamptz,updated_at timestamptz,PRIMARY KEY(organization_id,id),UNIQUE(organization_id,queue_position));
        CREATE TABLE effects(org uuid, position bigint);
        """
        subprocess.run(
            ["docker", "exec", "-i", cid, "psql", "-U", "postgres", "-v", "ON_ERROR_STOP=1"],
            input=setup,
            text=True,
            check=True,
        )
        yield url
    finally:
        subprocess.run(["docker", "rm", "-f", cid], capture_output=True, check=True)


def envelope(position, mark):
    key, now = identity()
    return ReceivedAnyEvent(
        id=key,
        writer="io.test.notes",
        event="NoteEvent",
        level="info",
        channel="business",
        position=position,
        acknowledged_mark=mark,
        written_at=now,
        envelope_kind="any",
        fields={},
    )


def test_declarations_are_reserved_and_scoped():
    schema = with_receipts(PluginSchema())
    assert schema.table("handled_events").unique == (("queue_position",),)
    assert all(t.mechanics and t.primary_key == ("id",) for t in schema.tables)
    with pytest.raises(ValueError):
        with_receipts(schema)


@pytest.mark.asyncio
async def test_race_cleanup_replay_and_rollback(dsn):
    org, other = uuid4(), uuid4()
    db = await asyncpg.connect(dsn)
    first, second = envelope(1, 1), envelope(2, 2)

    async def apply(owner, event, *, fail=False):
        storage = HandledEventsStorage(connection_params=dsn)
        await storage.open()

        async def change():
            await storage._execute("INSERT INTO effects VALUES($1,$2)", (owner, event.position))
            if fail:
                raise RuntimeError("effect failed")

        try:
            return await receive(storage, owner, event, change)
        finally:
            await storage.close()

    try:
        replies = await asyncio.gather(apply(org, first), apply(org, first))
        assert all(r.id == first.id and r.received for r in replies)
        await db.execute("UPDATE handled_events SET created_at=now()-interval '8 days'")
        assert (await apply(org, first)).received
        for wrong in (
            envelope(1, 1),
            first.model_copy(update={"position": 2}),
            first.model_copy(update={"acknowledged_mark": 2}),
        ):
            with pytest.raises(ValueError):
                await apply(org, wrong)
        with pytest.raises(RuntimeError):
            await apply(org, second, fail=True)
        assert await db.fetchval("SELECT saved_mark FROM event_receipt_marks WHERE id=$1", org) == 1
        assert await db.fetchval("SELECT id FROM handled_events WHERE organization_id=$1", org) == first.id
        await apply(org, second)
        await apply(org, first)
        await apply(other, first)
        assert [r[0] for r in await db.fetch("SELECT position FROM effects WHERE org=$1 ORDER BY position", org)] == [
            1,
            2,
        ]
        assert await db.fetchval("SELECT count(*) FROM effects WHERE org=$1", other) == 1
        assert await db.fetchval("SELECT saved_mark FROM event_receipt_marks WHERE id=$1", org) == 2
        assert [r[0] for r in await db.fetch("SELECT id FROM handled_events WHERE organization_id=$1", org)] == [
            second.id
        ]
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_repair_reuses_the_saved_effect_and_a_late_reply_cannot_cross_a_closed_gap(dsn):
    org = uuid4()
    first, last = envelope(41, 41), envelope(43, 43)
    db = await asyncpg.connect(dsn)
    try:
        # Simulate a lost reply followed by a repaired worker with a new connection.
        for item in (first, first, last, first, envelope(42, 41)):
            storage = HandledEventsStorage(connection_params=dsn)
            await storage.open()
            try:

                async def save(storage=storage, event=item):
                    await storage._execute("INSERT INTO effects VALUES($1,$2)", (org, event.position))

                reply = await receive(storage, org, item, save)
                assert reply.received and reply.id == item.id
            finally:
                await storage.close()
        assert [
            row[0] for row in await db.fetch("SELECT position FROM effects WHERE org=$1 ORDER BY position", org)
        ] == [41, 43]
        assert await db.fetchval("SELECT saved_mark FROM event_receipt_marks WHERE id=$1", org) == 43
        assert [row[0] for row in await db.fetch("SELECT id FROM handled_events WHERE organization_id=$1", org)] == [
            last.id
        ]
    finally:
        await db.close()
