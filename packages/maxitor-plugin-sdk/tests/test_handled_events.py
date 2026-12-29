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
        CREATE TABLE active_writers(
            organization_id uuid, installation_id uuid, release_id uuid, state text, enabled_since timestamptz
        );
        CREATE FUNCTION change_time(uuid) RETURNS timestamptz LANGUAGE plpgsql AS $$
        BEGIN PERFORM pg_advisory_xact_lock(hashtext('organization:' || $1::text)); RETURN clock_timestamp(); END $$;
        CREATE FUNCTION plugin_write_selection(uuid)
        RETURNS TABLE(installation_id uuid, release_id uuid, state text, enabled_since timestamptz)
        LANGUAGE sql STABLE AS $$
            SELECT installation_id, release_id, state, enabled_since FROM active_writers
            WHERE organization_id=$1 AND release_id::text=current_setting('application_name')
        $$;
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


@pytest.mark.asyncio
@pytest.mark.parametrize("change", ["current", "missing", "reinstall", "period", "release", "state", "unknown", "ambiguous"])
async def test_receipt_uses_only_the_signed_installation_after_waiting_for_the_organization(dsn, change):
    from datetime import UTC, datetime

    from maxitor_plugin_sdk.events.delivery_user import DeliveryUser
    from maxitor_plugin_sdk.events.events_role import EventsRole
    from maxitor_plugin_sdk.events.handled_events import RECEIPTS, ClaimEventAction, ClaimEventParams
    from maxitor_plugin_sdk.installation_authority import InstallationAuthority

    from aoa.action_machine.context import Context
    from aoa.action_machine.exceptions.access_denied import AccessDenied
    from aoa.action_machine.graph.node_graph_coordinator_factory import create_node_graph_coordinator
    from aoa.action_machine.runtime.action_product_machine import ActionProductMachine

    org, installation, release, period = uuid4(), uuid4(), uuid4(), datetime.now(UTC)
    authority = InstallationAuthority(organization_id=org, installation_id=installation, release=release, enabled_since=period)
    context = Context(user=DeliveryUser(
        user_id="core:events", session_id=str(uuid4()), roles=(EventsRole,), organization="atlas",
        organization_id=str(org), receiver="/events", installation=None if change == "missing" else authority,
    ))
    machine = ActionProductMachine(graph_coordinator=create_node_graph_coordinator())
    credential = {"dsn": dsn, "server_settings": {"application_name": str(release)}}
    storage = HandledEventsStorage(connection_params=credential)
    await storage.open()
    db = await asyncpg.connect(dsn)
    item = envelope(5, 5)

    async def claim():
        await storage.begin()
        try:
            result = await machine.run(context, ClaimEventAction(), ClaimEventParams(
                organization_id=org, event=item,
            ), {RECEIPTS: storage.get_wrapper_class()(storage)})
            await storage.commit()
            return result
        except BaseException:
            await storage.rollback()
            raise

    try:
        await db.execute("INSERT INTO active_writers VALUES($1,$2,$3,'enabled',$4)", org, installation, release, period)
        async with db.transaction():
            await db.fetchval("SELECT change_time($1)", org)
            delayed = asyncio.create_task(claim())
            if change != "missing":
                async with asyncio.timeout(4):
                    while not await db.fetchval(
                        "SELECT EXISTS(SELECT 1 FROM pg_locks WHERE locktype='advisory' AND NOT granted "
                        "AND pg_backend_pid()=ANY(pg_blocking_pids(pid)))"
                    ):
                        await asyncio.sleep(.01)
            if change == "reinstall":
                await db.execute("UPDATE active_writers SET installation_id=$1 WHERE organization_id=$2", uuid4(), org)
            elif change == "period":
                await db.execute("UPDATE active_writers SET enabled_since=enabled_since+interval '1 microsecond' WHERE organization_id=$1", org)
            elif change == "release":
                await db.execute("UPDATE active_writers SET release_id=$1 WHERE organization_id=$2", uuid4(), org)
            elif change == "state":
                await db.execute("UPDATE active_writers SET state='removing' WHERE organization_id=$1", org)
            elif change == "unknown":
                await db.execute("DELETE FROM active_writers WHERE organization_id=$1", org)
            elif change == "ambiguous":
                await db.execute("INSERT INTO active_writers VALUES($1,$2,$3,'enabled',$4)", org, uuid4(), release, period)
        if change == "current":
            assert (await delayed).apply
            assert not (await claim()).apply
            assert await db.fetchval("SELECT id FROM handled_events WHERE organization_id=$1", org) == item.id
        else:
            with pytest.raises(AccessDenied):
                await delayed
            assert not await db.fetchval("SELECT id FROM event_receipt_marks WHERE organization_id=$1", org)
            assert not await db.fetchval("SELECT id FROM handled_events WHERE organization_id=$1", org)
    finally:
        await db.close()
        await storage.close()
