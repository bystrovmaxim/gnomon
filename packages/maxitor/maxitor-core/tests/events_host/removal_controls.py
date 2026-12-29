"""Private, owned marketplace deployments, authenticated callers and deterministic worker interruptions."""

import asyncio
import hashlib
import json
import os
import secrets
import sys
from contextlib import AsyncExitStack, asynccontextmanager, nullcontext
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4

import events_host
import httpx
import jwt
from maxitor.core import server
from maxitor.core.extensions.event_intake import INTAKE
from maxitor.core.plugins.plugin_tokens import PLUGIN_TOKENS_CONNECTION_KEY
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from maxitor.core.plugins.storage.plugins_storage import PLUGINS_CONNECTION_KEY, PluginsStorage
from maxitor.core.plugins.storage.wheel_storage import WHEELS_CONNECTION_KEY, WheelStorage
from maxitor.core.presence.registry import PRESENCE_CONNECTION_KEY
from maxitor.core.settings import CoreSettings
from maxitor.core.storage.core_storage import CORE_CONNECTION_KEY, CoreStorage
from websockets.asyncio.client import connect

from aoa.action_machine.resources import PerCallConnection
from aoa.action_machine.resources.postgres import PostgresPool

from . import build, installation
from .optional_database import fresh_registry
from .reference_case import checked
from .reference_database import ReferenceHost
from .reference_server import Core, listener, machine, selection
from .removal_deployment import RemovalDeployment

HERE = Path(__file__).resolve().parent


@dataclass
class Gate:
    folder: Path
    point: str

    async def reached(self):
        async with asyncio.timeout(60):
            while not (self.folder / (self.point + ".reached")).exists():
                await asyncio.sleep(0.025)


class Installer:
    """Only the child's stdin receives its database password. No timing control enters the shipped service."""

    def __init__(self, case, name):
        self.case = case
        self.name = name
        self.process = None

    def log(self, event):
        path = self.case.folder / (self.name + ".jsonl")
        records = [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
        return [r for r in records if r["event"] == event]

    def alive(self):
        if self.process is None or self.process.returncode is not None:
            raise RuntimeError(f"The {self.name} installer stopped")

    async def start(self):
        assert self.process is None
        before = len(self.log("discovery"))
        with (self.case.folder / (self.name + ".log")).open("ab") as log:
            self.process = await asyncio.create_subprocess_exec(
                self.case.root / "host/bin/python", "-I", "-B", HERE / "removal_process.py",
                cwd=self.case.folder, env={"PATH": os.environ["PATH"]},
                stdin=asyncio.subprocess.PIPE, stdout=log, stderr=log,
            )
        self.process.stdin.write(json.dumps({"name": self.name, "dsn": self.case.db_info["installer"]}).encode())
        await self.process.stdin.drain()
        self.process.stdin.close()
        await self.discovered(before)

    async def discovered(self, before):
        async with asyncio.timeout(90):
            while len(self.log("discovery")) == before:
                self.alive()
                await asyncio.sleep(0.1)

    async def scan(self):
        before = len(self.log("discovery"))
        (self.case.folder / (self.name + ".scan")).touch()
        await self.discovered(before)

    async def stop(self):
        if self.process is not None:
            if self.process.returncode is None:
                self.process.kill()
            await self.process.wait()
            self.process = None


class Marketplace(ReferenceHost):
    """Ask the public installer to queue and deploy the reviewed release under real service logins."""

    async def install(self, name, path=None, *, wait=True):
        return await self.case.install(name, path, wait=wait)


class RemovalCase(RemovalDeployment):
    async def actor_headers(self):
        """Attach real writable sockets so the reviews live in the same tab as confirmation."""
        for socket in getattr(self, "sockets", {}).values():
            await socket.close()
        self.sockets = {}
        await super().actor_headers()
        for who, headers in self.headers.items():
            socket = await self.stack.enter_async_context(connect(
                self.origin.replace("http://", "ws://") + f"/api/v1/organizations/{self.code}/presence",
                additional_headers={"Cookie": headers["cookie"]}, origin="http://localhost:3000", proxy=None,
                close_timeout=1, max_queue=None,
            ))
            self.sockets[who] = socket
            async with asyncio.timeout(15):
                assert json.loads(await socket.recv())["type"] == "ready"
                await socket.send(json.dumps(dict(type="attach", binding=headers["x-maxitor-tab"], version=1)))
                assert json.loads(await socket.recv())["type"] == "attached"
                await socket.send(json.dumps(dict(type="view", page="/core/settings/plugins", view=1, active=True)))
                while True:
                    reply = json.loads(await socket.recv())
                    if reply["type"] != "roster_changed":
                        assert reply["type"] == "snapshot"
                        if who != "member":
                            assert self.core.presence.tabs[headers["x-maxitor-tab"]].page == "/core/settings/plugins"
                        break

    async def start_core(self):
        self.core_stack = await self.stack.enter_async_context(AsyncExitStack())
        pool = await self.core_stack.enter_async_context(PostgresPool(self.host.registry_dsn, min_size=1, max_size=10))

        def connection(kind):
            options = {"selection_link": self.selection} if kind is not CoreStorage else {}
            if kind is PluginRegistryStorage:
                options.update(removal_dsn=self.host.registry_dsn)
            return PerCallConnection(factory=lambda: kind(pool=pool, **options), finalize=lambda storage: storage.close())

        self.core = Core(self.host)
        self.core.keys = self.delivery_tokens
        self.resources = {
            INTAKE: self.intake,
            REGISTRY: connection(PluginRegistryStorage),
            PLUGINS_CONNECTION_KEY: connection(PluginsStorage),
            CORE_CONNECTION_KEY: connection(CoreStorage),
            PLUGIN_TOKENS_CONNECTION_KEY: self.core.keys,
            PRESENCE_CONNECTION_KEY: self.core.presence,
            WHEELS_CONNECTION_KEY: self.store,
        }
        settings = CoreSettings(session_secret=self.core.secret, removal_socket=self.folder / "primary.sock")
        self.app = server.create_app(settings, resources=self.resources, machine=machine())
        await self.core_stack.enter_async_context(self.app.router.lifespan_context(self.app))
        self.origin = await self.core_stack.enter_async_context(listener(self.app))
        for peer in self.peers:
            peer.core, peer.origin = self.core, self.origin
            await peer.actor_headers()

    async def review(self, name="notes", *, actor="admin"):
        data = dict(code=self.code, passport_id=self.host.passports[name], installation_id=str(self.installations[name]), operation="remove")
        return checked(await self.core_request("POST", "/api/v1/plugins/preview", actor=actor, json=data))

    async def confirm(self, plan, name="notes", *, actor="admin", typed=None):
        data = dict(
            code=self.code, passport_id=self.host.passports[name], installation_id=plan["removal"]["installation_id"],
            name=name if typed is None else typed, review=plan["review"],
        )
        return await self.core_request("POST", "/api/v1/plugins/remove", actor=actor, json=data)

    @asynccontextmanager
    async def pause(self, point):
        assert point in {"before_install", "before_batch", "within_batch", "after_batch", "before_finish"}
        path = self.folder / (point + ".arm")
        path.touch(exist_ok=False)
        try:
            yield Gate(self.folder, point)
        finally:
            path.unlink(missing_ok=True)
            (self.folder / (point + ".reached")).unlink(missing_ok=True)


async def _additional_members(admin, info):
    other = uuid4()
    info["admin2"] = str(other)
    await admin.execute(
        """INSERT INTO account(id,name,email,policy_version,policy_accepted_at,policy_accepted_ip,created_at)
           VALUES($1,'Second approver','second@example.test',1,now(),'127.0.0.1',now())""", other,
    )
    stage = uuid4()
    await admin.execute(
        """INSERT INTO organization(id,name,code,created_by,created_at,who_may_invite)
           VALUES ($1,'Release staging','staging',$2,now(),'any_user')""", stage, UUID(info["admin"]),
    )
    for organization in (UUID(events_host.ORG), UUID(events_host.BIRCH), stage):
        for role in (("admin", "member", "admin2") if organization == stage else ("admin2",)):
            await admin.execute(
                """INSERT INTO "user"(organization_id,id,account_id,name,is_admin,status,created_at)
                   VALUES ($1,$2,$3,$4,$5,'active',now())""", organization, uuid4(), UUID(info[role]), role, role != "member",
            )
    await admin.execute(
        """INSERT INTO user_versions(organization_id,id,valid_from_at,operation,account_id,name,is_admin,status,created_at)
           SELECT organization_id,id,created_at,'Fixture',account_id,name,is_admin,status,created_at FROM "user"
           WHERE organization_id=$1 OR account_id=$2""", stage, other,
    )
    return stage


@asynccontextmanager
async def scenario(root, state, case_name, *, plugins=("notes",), beta=("notes",), recovery=True):
    """Own only this case's private database, actors and worker. Nothing is borrowed from a developer stand."""
    assert installation.owned(root) == state and case_name.replace("-", "").replace("_", "").isalnum()
    paths = build.removal_releases(root)
    group = "removal-" + case_name + "-" + secrets.token_hex(4)
    async with fresh_registry(root, state, group) as (info, admin, child), AsyncExitStack() as stack:
        folder = Path(stack.enter_context(TemporaryDirectory(prefix="rm-", dir="/tmp")))
        runtime = folder / "runtime"
        runtime.mkdir(mode=0o700)
        helpers = [root / "plugins", root / "removal/dashboard/unpacked", root / "removal/projects/unpacked"]
        stack.enter_context(patch.object(sys, "path", [*(str(path) for path in helpers), *sys.path]))
        if not recovery:
            stack.enter_context(patch.object(server, "_recovery_task", return_value=nullcontext()))
            stack.enter_context(patch.object(server, "_reconcile_losses", AsyncMock(return_value=False)))
        stage = await _additional_members(admin, info)
        registry = PluginRegistryStorage(connection_params=info["app"])
        installer = PluginRegistryStorage(connection_params=info["installer"])
        for store in (registry, installer):
            await store.open()
            stack.push_async_callback(store.close)
        access = SimpleNamespace(
            root=root, runtime=runtime, admin=admin, registry=registry, main=info, secondary=info,
            accounts={role: UUID(info[role]) for role in ("admin", "admin2", "member")},
        )
        hosts = (
            Marketplace(access, UUID(events_host.ORG), "atlas"),
            Marketplace(access, UUID(events_host.BIRCH), "birch"),
            Marketplace(access, stage, "staging"),
        )
        hosts[0]._other, hosts[1]._other = hosts[1], hosts[0]
        hosts[1].other_organization_id = hosts[0].organization_id
        for host in hosts:
            await host._actors()
        current = selection(hosts[0])
        registry._selection_link = installer._selection_link = current
        resources = {}
        worker, web = secrets.token_hex(32), secrets.token_hex(32)
        service = await stack.enter_async_context(events_host.service(
            info, credentials={role: hashlib.sha256(key.encode()).hexdigest() for role, key in (("web", web), ("worker", worker))},
            service_key=worker, resources=resources,
        ))
        cases = tuple(RemovalCase(root, host) for host in hosts)
        main = cases[0]
        primary, competing = Installer(main, "primary"), Installer(main, "competing")
        offers, running = {}, {}
        client = await stack.enter_async_context(httpx.AsyncClient(trust_env=False, timeout=30))
        for case in cases:
            case.stack = stack
            case.client = client
            case.host.case = case
            case.folder, case.child = folder, child
            case.selection = current
            case.peers, case.beta = cases, cases[1]
            case.db_info, case.paths = info, paths
            case.intake, case.delivery_tokens = resources["intake"], resources["tokens"]
            case.service, case.worker_key, case.web_key = service, worker, web
            case.store = WheelStorage(folder / "store")
            case.installer, case.competitor = primary, competing
            case.registry_installer = installer
            case.offers, case.running = offers, running
        await main.start_core()
        # PyJWKClient's first fetch is synchronous. Supply the actual live public set without blocking its own event loop.
        def public_keys(reader):
            assert reader.uri == main.origin + "/api/v1/jwks"
            return main.core.keys.jwks()

        stack.enter_context(patch.object(jwt.PyJWKClient, "fetch_data", public_keys))
        stack.push_async_callback(primary.stop)
        stack.push_async_callback(competing.stop)
        await primary.start()
        for case, names in ((main, plugins), (main.beta, beta)):
            for name in names:
                await case.host.install(name)
        yield main
