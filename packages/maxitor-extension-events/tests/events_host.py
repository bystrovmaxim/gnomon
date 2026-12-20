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
from maxitor.core.extensions.migrate import Script, apply_pending, pending
from maxitor.core.extensions.preflight import Candidate, Plan, Prepared
from maxitor.core.extensions.registered_socket import registered_sockets
from maxitor.core.plugins.plugin_tokens import PluginTokensController
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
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
WRITER = "io.test.notes"
BIRCH = str(uuid4())


@pytest.fixture(scope="module")
def database(packaged, request):
    password = secrets.token_hex(20)
    ident = subprocess.check_output(
        [
            "docker",
            "run",
            "--detach",
            "--rm",
            "--tmpfs",
            "/var/lib/postgresql/data",
            "--publish",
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
            probe = subprocess.run(
                ["docker", "exec", ident, "pg_isready", "-U", "postgres", "-h", "127.0.0.1"], capture_output=True
            )
            if probe.returncode == 0:
                break
            time.sleep(0.2)
        assert probe.returncode == 0
        address = subprocess.check_output(["docker", "port", ident, "5432/tcp"], text=True).strip()
        assert address.startswith("127.0.0.1:")
        dsns = {
            user: f"postgresql://{user}:{password}@{address}/postgres" for user in ("postgres", "ext_events", "app")
        }
        dsns["package"] = packaged
        mode = getattr(request, "param", None)
        asyncio.run(provision(dsns, upgrade=mode == "upgrade", existing_queues=mode == "existing_queues"))
        yield dsns
    finally:
        subprocess.run(["docker", "rm", "--force", ident], check=True, capture_output=True)


async def provision(database, *, upgrade=False, existing_queues=False):
    admin = await asyncpg.connect(database["postgres"])
    try:
        password = database["postgres"].split("@")[0].split(":")[-1]
        await admin.execute("CREATE ROLE maxitor_installer; CREATE EXTENSION btree_gist")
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
        await admin.execute("RESET ROLE; SET ROLE app; SET search_path TO app, public")
        await admin.execute(
            files("maxitor.core").joinpath("migrations/platform/0004_event_service_keys.sql").read_text()
        )
        await admin.execute("""
            CREATE TABLE organization (id uuid PRIMARY KEY, code text);
            CREATE TABLE plugin (id uuid PRIMARY KEY, passport_id text, name text, title text DEFAULT 'Plugin');
            CREATE TABLE plugin_process (id uuid,plugin_version_id uuid,kind text,address text);
            CREATE TABLE plugin_version (id uuid PRIMARY KEY, plugin_id uuid, service_key_hash text,
                version text DEFAULT '1.0.0', sha256 text DEFAULT 'abc',
                state text DEFAULT 'active', core_range text DEFAULT '>=4,<5');
            CREATE TABLE plugin_dependency (plugin_version_id uuid, passport_id text,
                id uuid DEFAULT gen_random_uuid(), version_range text DEFAULT '>=1,<2');
            CREATE TABLE plugin_optional_dependencies (id uuid PRIMARY KEY, plugin_version_id uuid,
                passport_id text, provider_name text, version_range text, created_at timestamptz, updated_at timestamptz);
            CREATE TABLE organization_plugin_versions (id uuid, organization_id uuid, plugin_version_id uuid,
                state text, valid_from_at timestamptz, valid_to_at timestamptz);
            CREATE TABLE plugin_event_subscriptions (id uuid PRIMARY KEY, plugin_version_id uuid, writer_key text,
                receiver text, receiver_schema text, any_event bool, any_channel bool, any_level bool, ordinal integer);
            CREATE TABLE plugin_event_names (id uuid, plugin_event_subscription_id uuid, name text);
            CREATE TABLE plugin_event_channels (id uuid, plugin_event_subscription_id uuid, channel_code text);
            CREATE TABLE plugin_event_levels (id uuid, plugin_event_subscription_id uuid, level_code text);
            CREATE TABLE plugin_event_journals (id uuid, plugin_version_id uuid, scope text, receiver text, receiver_schema text);
            CREATE TABLE organization_journal_grants (id uuid, organization_id uuid, organization_plugin_id uuid,
                plugin_version_id uuid, generation uuid, started_at timestamptz, ended_at timestamptz, wheel_digest text);
            CREATE TABLE organization_plugin (id uuid PRIMARY KEY, organization_id uuid, plugin_version_id uuid,
                state text, plugin_id uuid, UNIQUE (organization_id, id));
            CREATE TABLE plugin_event_captures (plugin_version_id uuid, id uuid DEFAULT gen_random_uuid());
            CREATE TABLE plugin_event_types (id uuid, plugin_version_id uuid, name text, payload_schema text,
                schema_digest text);
            CREATE TABLE plugin_event_offers (id uuid, plugin_event_type_id uuid, channel_code text, level_code text);
            CREATE TABLE channel_codes (code text PRIMARY KEY);
            CREATE TABLE level_codes (code text PRIMARY KEY);
            INSERT INTO channel_codes VALUES ('debug'), ('business'), ('security'), ('compliance'), ('error');
            INSERT INTO level_codes VALUES ('info'), ('warning'), ('critical');
        """)
        await admin.execute(
            files("maxitor.core").joinpath("migrations/plugins/0014_plugin_event_periods.sql").read_text()
        )
        plugin = uuid4()
        await admin.execute("INSERT INTO organization VALUES ($1,'atlas')", ORG)
        await admin.execute("INSERT INTO plugin VALUES ($1, 'io.test.notes', 'notes')", plugin)
        await admin.execute(
            "INSERT INTO plugin_version VALUES ($1, $2, $3)",
            VERSION,
            plugin,
            hashlib.sha256(SERVICE.encode()).hexdigest(),
        )
        await admin.execute("INSERT INTO organization VALUES ($1,'birch')", BIRCH)
        for org in (ORG, BIRCH):
            await admin.execute(
                "INSERT INTO organization_plugin VALUES ($1,$2,$3,'enabled',$4)", uuid4(), org, VERSION, plugin
            )
        await admin.execute("""INSERT INTO organization_plugin_versions
            SELECT id, organization_id, plugin_version_id, state, '2024-01-01', NULL FROM organization_plugin""")
        await admin.execute("INSERT INTO plugin_event_captures VALUES ($1)", VERSION)
        await admin.execute(
            "INSERT INTO plugin_event_types VALUES ($1,$2,'ItemAddedEvent','{}',$3)",
            uuid4(), VERSION, hashlib.sha256(b"{}").hexdigest(),
        )
    finally:
        await admin.close()
    if upgrade:
        first = database["package"] / "migrations/0001_event_submissions.sql"
        script = Script.read("events", first.name, first.read_bytes())
        async with PostgresPool(database["ext_events"], min_size=1, max_size=2) as pool:
            ledger = ExtensionMigrationsStorage(pool=pool)
            await ledger.open()
            try:
                await apply_pending(ledger, "events", "1.0.0", (script,), 0)
            finally:
                await ledger.close()
        db = await asyncpg.connect(database["ext_events"])
        try:
            rows = [fact(), fact()]
            for row in rows:
                await db.execute(
                    """INSERT INTO event_submissions(id,writer_key,writer_release,record,created_at)
                                    VALUES($1,$2,$3,$4,now())""",
                    row["id"],
                    WRITER,
                    VERSION,
                    json.dumps(row),
                )
            await db.execute("""INSERT INTO event_submissions(id,writer_key,writer_release,reason,created_at)
                                VALUES($1,$2,$3,'unknown_organization',now())""", fact()["id"], WRITER, VERSION)
            database["staged"] = rows
        finally:
            await db.close()
    if existing_queues:
        return
    # Let the host apply the wheel's migrations once and verify the prefix on each restart.
    async with service(database):
        pass


def fact():
    key, stamp = identity()
    return {
        "id": key,
        "organization_id": ORG,
        "written_at": stamp,
        "event": "ItemAddedEvent",
        "channel": "business",
        "level": "info",
        "metadata_only": True,
    }


@asynccontextmanager
async def service(database, *, credentials=None, service_key=SERVICE, resources=None, plugin_pool=None, **overrides):
    package = database["package"]
    (wheel,) = package.parent.glob("*.whl")
    reviewed = review(wheel.read_bytes())
    passport = reviewed.passport
    (installed,) = distributions(path=[str(package.parent)])
    (point,) = installed.entry_points.select(group="maxitor.extensions")
    entry = Entry(passport.id, reviewed.name, passport.version, wheel.name, reviewed.sha256, passport.sockets)
    scripts = tuple(
        Script.read(entry.id, file.name, file.read_bytes()) for file in sorted((package / "migrations").glob("*.sql"))
    )
    settings = {key: str(overrides.get(key, 1000)) for key in passport.settings}
    settings["MAXITOR_EVENTS_MAX_BATCH"] = str(overrides.get("MAXITOR_EVENTS_MAX_BATCH", 100))
    candidate = Candidate(entry, passport, reviewed.package, point, scripts, settings if passport.settings else {})
    target = select_core(version("maxitor"))
    intake = EventIntakeController(credentials or {})
    runtime = EventMachine()
    tokens = PluginTokensController(Ed25519PrivateKey.generate())
    if resources is not None:
        resources.update(intake=intake,tokens=tokens,candidate=candidate,target=target)
    plugins = PerCallConnection(
        factory=lambda: (
            PluginsStorage(pool=plugin_pool)
            if plugin_pool is not None
            else PluginsStorage(connection_params=database["app"])
        ),
        finalize=lambda storage: storage.close(),
    )
    registry = PerCallConnection(
        factory=lambda: (
            PluginRegistryStorage(pool=plugin_pool)
            if plugin_pool is not None
            else PluginRegistryStorage(connection_params=database["app"])
        ),
        finalize=lambda storage: storage.close(),
    )
    app = create_app(
        CoreSettings(session_secret="test-only"),
        resources={"event_intake": intake, "plugin_tokens": tokens, "plugins": plugins, REGISTRY: registry},
    )
    async with PostgresPool(database["ext_events"], min_size=1, max_size=4) as pool, AsyncExitStack() as stack:
        ledger = ExtensionMigrationsStorage(pool=pool)
        await ledger.open()
        stack.push_async_callback(ledger.close)
        rows = await ledger.ledger(entry.id)
        item = Prepared(candidate, ledger, pool, pending(entry.id, entry.version, scripts, rows), len(rows))
        plan = Plan(
            SimpleNamespace(site=package.parent,generation="a"*32,recheck=lambda: None),
            SimpleNamespace(extensions=(entry,)),
            target,
            registered_sockets(),
            (item,),
        )
        await _bind(plan, stack, runtime, intake)
        assert len(await ledger.ledger(entry.id)) == len(scripts)
        transport = httpx.ASGITransport(app=app)
        async with (
            app.router.lifespan_context(app),
            IntakeClient("http://core", service_key, transport=transport) as client,
        ):
            yield client
