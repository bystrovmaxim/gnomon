"""Create fresh PostgreSQL cases from the inspected extension and plugin wheels."""

import asyncio
import hashlib
import json
import secrets
from contextlib import asynccontextmanager
from uuid import uuid4

import asyncpg
import events_host as host
import fixtures_events as registry
import httpx
from maxitor_plugin_sdk.plugin_schema import read_plugin_schema
from plugin_database import prepare_plugin
from worker_fixture import Worker

from . import installation
from .controls import Actor


def database(root, postgres):
    return {
        **{
            role: postgres.replace("://postgres:", f"://{role}:") + "/postgres"
            for role in ("postgres", "app", "ext_events")
        },
        "package": root / "package/maxitor_events",
    }


async def initialize(db):
    await host.provision(db)
    admin = await asyncpg.connect(db["postgres"])
    try:
        for role in ("ext_events", "app"):
            secret = secrets.token_hex(20)
            await admin.execute(f"ALTER ROLE {role} PASSWORD '{secret}'")
            db[role] = f"postgresql://{role}:{secret}@" + db["postgres"].split("@")[1]
    finally:
        await admin.close()


@asynccontextmanager
async def fresh(root, state, name, *, track_commits=False):
    with installation.isolated(state, name, track_commits=track_commits) as (child, postgres):
        db = database(root, postgres)
        await initialize(db)
        observer = await registry.observer(db)
        try:
            yield db, observer, child
        finally:
            await observer.close()


def plugin_db(root, db, name):
    schema = read_plugin_schema(root / f"plugins/maxitor_{name}/schema.yaml")
    return prepare_plugin(db["postgres"].rsplit("/", 1)[0], schema)


def invitation():
    return registry.offered(
        "InvitationAcceptedEvent",
        fields=dict(
            organization_id=host.ORG,
            invitation_id=str(uuid4()),
            user_id=str(uuid4()),
            account_id=str(uuid4()),
            is_admin=False,
        ),
    )


def web(key):
    return dict(service_key=key, credentials={"web": hashlib.sha256(key.encode()).hexdigest()})


async def submit(db, rows, **options):
    async with host.service(db, **options) as client:
        result = await client.submit(rows)
        assert result.status_code == 200
        assert result.json()["results"] == [{"id": r["id"], "status": "accepted"} for r in rows]


def ack(row):
    return httpx.Response(200, json={"id": row["id"], "received": True})


async def delivered(db, expected, handler=None, at=None):
    seen = []

    async def receive(request):
        row = json.loads(request.content)
        seen.append(row["id"])
        return await handler(row) if handler else ack(row)

    worker = Worker(db, receive)
    for _ in expected:
        assert (await worker.step(at)).status == "delivered"
    assert seen == expected
    return seen


class Plugins:
    def __init__(self, root, db):
        self.root = root
        self.dbs = {
            name: plugin_db(root, db, folder) for name, folder in (("notes", "notes"), ("journal", "event_log"))
        }
        self.grant = None

    @classmethod
    def restore(cls, root, postgres, record):
        instance = cls.__new__(cls)
        instance.root = root
        instance.grant = record["grant"]
        instance.dbs = {k: postgres + "/" + name for k, name in record["databases"].items()}
        return instance

    async def request(self, plugin, **data):
        return await asyncio.to_thread(
            Actor(self.root, "plugin.py", plugin=plugin, dsn=self.dbs[plugin], grant=self.grant, **data).wait
        )
