"""Real worker-to-observer delivery in a disposable catalog, with replaceable HTTP timing."""

import asyncio
import hashlib
import secrets
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from uuid import UUID, uuid4

import asyncpg
import httpx
from events_host import ORG
from maxitor.core.plugins.storage.plugin_event_storage import ENABLED_PERIODS
from maxitor_plugin_sdk.events.intake_client import IntakeClient
from maxitor_plugin_sdk.plugin_schema import read_plugin_schema
from optional_receiver import worker_service
from plugin_database import ATLAS, BIRCH, prepare_plugin
from worker_fixture import Worker

from .controls import Actor

OBSERVER = "io.test.optional-observer"


async def observer_request(root, *, variant, release, dsn, jwks, method, path, authorization, content=None):
    """Send the signed request to the observer unpacked in this private stand."""
    actor = Actor(
        root,
        "optional_receiver.py",
        variant=variant,
        release=release,
        dsn=dsn,
        jwks=jwks,
        method=method,
        path=path,
        authorization=authorization,
        content=content,
    )
    pending = asyncio.create_task(asyncio.to_thread(actor.wait))
    try:
        result = await asyncio.shield(pending)
    except asyncio.CancelledError:
        if actor.process.poll() is None:
            actor.process.kill()
        await asyncio.gather(pending, return_exceptions=True)
        raise
    return httpx.Response(result["status"], json=result["result"])


class Transport:
    def __init__(self, root, db, conn, organization):
        self.root = root
        self.db = db
        self.conn = conn
        self.organization = str(organization)
        self.worker_key, self.web_key = secrets.token_hex(24), secrets.token_hex(24)
        self.credentials = {
            "worker": hashlib.sha256(self.worker_key.encode()).hexdigest(),
            "web": hashlib.sha256(self.web_key.encode()).hexdigest(),
        }
        self.resources = {}

    async def select(self, variant, release):
        """Switch the active package without resetting the subscriber's durable effects."""
        site = self.root / "optional" / variant / "unpacked" / "optional_observer"
        assert (site / "app.py").is_file()
        if "observer" not in self.db:
            schema = read_plugin_schema(site / "schema.yaml")
            self.db["observer"] = await asyncio.to_thread(prepare_plugin, self.db["postgres"].rsplit("/", 1)[0], schema)
        self.variant = variant
        self.release = str(release)
        variants = self.db.setdefault("observer_variants", {})
        variants[self.release] = variant
        # An upgrade in Atlas does not replace Birch's copy of the application.
        rows = await self.conn.fetch(
            """SELECT o.code, op.plugin_version_id::text AS release
                 FROM organization_plugin op JOIN organization o ON o.id=op.organization_id
                 JOIN plugin p ON p.id=op.plugin_id WHERE p.passport_id=$1""",
            OBSERVER,
        )
        self.targets = {row["code"]: (variants[row["release"]], row["release"]) for row in rows}

    def publisher(self, key):
        return IntakeClient("http://core", key, transport=httpx.ASGITransport(app=self.resources["app"]))

    def worker(self, handler=None):
        return Worker(self.db, handler or self.receive, resolve=self.resolve)

    async def _request(self, method, path, authorization, content=None):
        variant, release = self.targets[path.split("/")[4]]
        return await observer_request(
            self.root, variant=variant, release=release, dsn=self.db["observer"], jwks=self.resources["tokens"].jwks(),
            method=method, path=path, authorization=authorization, content=content,
        )

    async def _mirror_selection(self, code):
        """Only this legacy stand keeps the fixture plugin in a database separate from its registry."""
        organization = UUID({"atlas": ATLAS, "birch": BIRCH}[code])
        registry = await asyncpg.connect(self.db["postgres"])
        try:
            selected = await registry.fetchrow(ENABLED_PERIODS + """
                SELECT s.id, op.plugin_version_id, s.since
                FROM starts s JOIN organization_plugin op ON op.organization_id=$1 AND op.id=s.id
                JOIN plugin p ON p.id=op.plugin_id WHERE p.passport_id=$2""", organization, OBSERVER,
            )
        finally:
            await registry.close()
        plugin = await asyncpg.connect(self.db["observer"])
        try:
            async with plugin.transaction():
                await plugin.execute("DELETE FROM active_writers WHERE organization_id=$1", organization)
                if selected:
                    await plugin.execute("INSERT INTO active_writers VALUES ($1,$2,$3,$4)", organization, *selected)
        finally:
            await plugin.close()

    async def receive(self, request):
        """Forward the actual worker credential and stored envelope unchanged."""
        assert request.url.path.startswith("/p/optional_observer/api/")
        await self._mirror_selection(request.url.path.split("/")[4])
        return await self._request("POST", request.url.path, request.headers["authorization"], request.content.decode())

    async def count(self, organization=None):
        code = {ATLAS: "atlas", BIRCH: "birch"}[str(organization or self.organization)]
        token = self.resources["tokens"].issue(
            OBSERVER, str(uuid4()), str(uuid4()), code, ["member"], datetime.now(UTC)
        )
        result = await self._request("GET", f"/p/optional_observer/api/{code}/result", "Bearer " + token)
        assert result.status_code == 200, result.status_code
        return result.json()["count"]

    async def mark(self, organization=None):
        reader = await asyncpg.connect(self.db["observer"])
        try:
            return (
                await reader.fetchval(
                    "SELECT saved_mark FROM event_receipt_marks WHERE organization_id=$1",
                    UUID(str(organization or self.organization)),
                )
                or 0
            )
        finally:
            await reader.close()


@asynccontextmanager
async def transport(root, db, conn, variant, *, organization=ORG, release):
    endpoint = Transport(root, db, conn, organization)
    await endpoint.select(variant, release)
    async with worker_service(
        db, endpoint.worker_key, credentials=endpoint.credentials, resources=endpoint.resources
    ) as resolve:
        endpoint.resolve = resolve
        yield endpoint
