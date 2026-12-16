"""Run through the service API, the live binding and the private PostgreSQL resource."""

import asyncio
import hashlib
import json
import os
import secrets
import subprocess
import time
from contextlib import AsyncExitStack, asynccontextmanager
from importlib.metadata import distributions, version
from importlib.resources import files
from types import SimpleNamespace
from uuid import uuid4

import asyncpg
import httpx
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from maxitor.core.extensions.activate import _bind
from maxitor.core.extensions.event_intake import EventIntakeController
from maxitor.core.extensions.migrate import Script, pending
from maxitor.core.extensions.preflight import Candidate, Plan, Prepared
from maxitor.core.extensions.registered_socket import registered_sockets
from maxitor.core.plugins.plugin_tokens import PluginTokensController
from maxitor.core.plugins.storage.plugins_storage import PluginsStorage
from maxitor.core.server import create_app
from maxitor.core.settings import CoreSettings
from maxitor.core.storage.extension_migrations_storage import ExtensionMigrationsStorage
from maxitor_plugin_sdk.core_target import select_core
from maxitor_plugin_sdk.events.identity import identity
from maxitor_plugin_sdk.events.intake_client import IntakeClient
from maxitor_plugin_sdk.events.machine import EventMachine
from maxitor_plugin_sdk.extensions.lock import Entry
from maxitor_plugin_sdk.extensions.wheel import review

from aoa.action_machine.resources import PerCallConnection
from aoa.action_machine.resources.postgres import PostgresPool

SERVICE = secrets.token_hex(24)
ORG = str(uuid4())
VERSION = str(uuid4())


@pytest.fixture(scope="module")
def database(packaged):
    password = secrets.token_hex(20)
    ident = subprocess.check_output(
        ["docker", "run", "--detach", "--rm", "--tmpfs", "/var/lib/postgresql/data", "--publish", "127.0.0.1::5432",
         "--env", "POSTGRES_PASSWORD", "postgres:16"],
        env={**os.environ, "POSTGRES_PASSWORD": password}, text=True,
    ).strip()
    try:
        for _ in range(100):
            probe = subprocess.run(["docker", "exec", ident, "pg_isready", "-U", "postgres", "-h", "127.0.0.1"],
                                   capture_output=True)
            if probe.returncode == 0:
                break
            time.sleep(0.2)
        assert probe.returncode == 0
        address = subprocess.check_output(["docker", "port", ident, "5432/tcp"], text=True).strip()
        assert address.startswith("127.0.0.1:")
        dsns = {user: f"postgresql://{user}:{password}@{address}/postgres" for user in ("postgres", "ext_events", "app")}
        dsns["package"] = packaged
        asyncio.run(provision(dsns))
        yield dsns
    finally:
        subprocess.run(["docker", "rm", "--force", ident], check=True, capture_output=True)


async def provision(database):
    admin = await asyncpg.connect(database["postgres"])
    try:
        password = database["postgres"].split("@")[0].split(":")[-1]
        await admin.execute("CREATE ROLE maxitor_installer")
        for name in ("ext_events", "app"):
            await admin.execute(f"CREATE ROLE {name} LOGIN PASSWORD '{password}'")
            owner = "maxitor_installer" if name == "ext_events" else "app"
            await admin.execute(f"CREATE SCHEMA {name} AUTHORIZATION {owner}")
            await admin.execute(f"ALTER ROLE {name} SET search_path = {name}")
        ledger = files("maxitor.plugin_installer").joinpath("extensions/extension_migrations.sql")
        await admin.execute("SET ROLE maxitor_installer; SET search_path TO ext_events")
        await admin.execute(ledger.read_text())
        await admin.execute("GRANT USAGE, CREATE ON SCHEMA ext_events TO ext_events")
        await admin.execute("GRANT SELECT, INSERT ON extension_migrations TO ext_events")
        await admin.execute("RESET ROLE; SET ROLE app; SET search_path TO app")
        await admin.execute("""
            CREATE TABLE organization (id uuid PRIMARY KEY);
            CREATE TABLE plugin (id uuid PRIMARY KEY, passport_id text);
            CREATE TABLE plugin_version (id uuid PRIMARY KEY, plugin_id uuid, service_key_hash text);
            CREATE TABLE organization_plugin (id uuid PRIMARY KEY, organization_id uuid, plugin_version_id uuid, state text);
            CREATE TABLE plugin_event_captures (plugin_version_id uuid);
            CREATE TABLE plugin_event_types (id uuid, plugin_version_id uuid, name text, payload_schema text);
            CREATE TABLE plugin_event_offers (id uuid, plugin_event_type_id uuid, channel_code text, level_code text);
        """)
        plugin = uuid4()
        await admin.execute("INSERT INTO organization VALUES ($1)", ORG)
        await admin.execute("INSERT INTO plugin VALUES ($1, 'io.test.notes')", plugin)
        await admin.execute("INSERT INTO plugin_version VALUES ($1, $2, $3)", VERSION, plugin, hashlib.sha256(SERVICE.encode()).hexdigest())
        await admin.execute("INSERT INTO organization_plugin VALUES ($1, $2, $3, 'enabled')", uuid4(), ORG, VERSION)
        await admin.execute("INSERT INTO plugin_event_captures VALUES ($1)", VERSION)
        await admin.execute("INSERT INTO plugin_event_types VALUES ($1, $2, 'ItemAddedEvent', '{}')", uuid4(), VERSION)
    finally:
        await admin.close()
    # Let the host apply the wheel's migration as ext_events. Every later start checks the ledger.
    async with service(database):
        pass


def fact():
    key, stamp = identity()
    return {"id": key, "organization_id": ORG, "written_at": stamp, "event": "ItemAddedEvent",
            "channel": "business", "level": "info", "metadata_only": True}


@asynccontextmanager
async def service(database):
    package = database["package"]
    (wheel,) = package.parent.glob("*.whl")
    reviewed = review(wheel.read_bytes())
    passport = reviewed.passport
    (installed,) = distributions(path=[str(package.parent)])
    (point,) = installed.entry_points.select(group="maxitor.extensions")
    entry = Entry(passport.id, reviewed.name, passport.version, wheel.name, reviewed.sha256, passport.sockets)
    scripts = tuple(Script.read(entry.id, file.name, file.read_bytes()) for file in sorted((package / "migrations").glob("*.sql")))
    candidate = Candidate(entry, passport, reviewed.package, point, scripts, {})
    target = select_core(version("maxitor"))
    intake = EventIntakeController({})
    runtime = EventMachine()
    tokens = PluginTokensController(Ed25519PrivateKey.generate())
    plugins = PerCallConnection(factory=lambda: PluginsStorage(connection_params=database["app"]),
                                finalize=lambda storage: storage.close())
    app = create_app(CoreSettings(session_secret="test-only"),
                     resources={"event_intake": intake, "plugin_tokens": tokens, "plugins": plugins})
    async with PostgresPool(database["ext_events"], min_size=1, max_size=3) as pool, AsyncExitStack() as stack:
        ledger = ExtensionMigrationsStorage(pool=pool)
        await ledger.open()
        stack.push_async_callback(ledger.close)
        rows = await ledger.ledger(entry.id)
        item = Prepared(candidate, ledger, pool, pending(entry.id, entry.version, scripts, rows), len(rows))
        plan = Plan(SimpleNamespace(site=package.parent), SimpleNamespace(extensions=(entry,)), target, registered_sockets(), (item,))
        await _bind(plan, stack, runtime, intake)
        assert len(await ledger.ledger(entry.id)) == 1
        async with IntakeClient("http://core", SERVICE, transport=httpx.ASGITransport(app=app)) as client:
            yield client


@pytest.mark.asyncio
async def test_private_queue_survives_lost_reply_and_service_restart(database):
    first, middle, last = fact(), {**fact(), "organization_id": str(uuid4())}, fact()
    rows = [first, middle, last]
    expected = {"results": [{"id": first["id"], "status": "accepted"},
                            {"id": middle["id"], "status": "refused", "reason": "unknown_organization"},
                            {"id": last["id"], "status": "accepted"}]}
    async with service(database) as client:
        result = await client.submit(rows)
        assert result.status_code == 200, result.text
        assert result.json() == expected
    async with service(database) as client:
        replies = await asyncio.gather(client.submit(rows), client.submit(rows))
        assert all(reply.json() == expected for reply in replies)
    observer = await asyncpg.connect(database["postgres"])
    try:
        data = await observer.fetch("SELECT id, record, reason FROM ext_events.event_submissions WHERE id=ANY($1::uuid[]) ORDER BY position", [r["id"] for r in rows])
        assert [str(row["id"]) for row in data] == [r["id"] for r in rows]
        assert data[1]["record"] is None and data[1]["reason"] == "unknown_organization"
        assert json.loads(data[0]["record"]) == first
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
        saved = await observer.fetch("SELECT record FROM ext_events.event_submissions WHERE id=$1", row["id"])
        assert [json.loads(item["record"]) for item in saved] == [row]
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
        await admin.execute("UPDATE app.plugin SET passport_id = 'io.test.other'")
        async with service(database) as other:
            reply = await other.submit([row])
            assert reply.json() == {"results": [{"id": row["id"], "status": "refused", "reason": "identity_conflict"}]}
        saved = await admin.fetchrow("SELECT writer_key, reason FROM ext_events.event_submissions WHERE id=$1", row["id"])
        assert tuple(saved) == ("io.test.notes", None)
    finally:
        await admin.execute("UPDATE app.plugin SET passport_id = 'io.test.notes'")
        await admin.close()
