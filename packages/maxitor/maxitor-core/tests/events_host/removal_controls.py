"""Private, owned marketplace deployments, authenticated callers and deterministic worker interruptions."""

import asyncio
import hashlib
import importlib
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

import asyncpg
import events_host
import httpx
import jwt
from maxitor.core import server
from maxitor.core.extensions.event_intake import INTAKE
from maxitor.core.plugins.actions.build_frontend_action import BuildFrontendAction, BuildParams
from maxitor.core.plugins.delegation_guard import DelegationGuard
from maxitor.core.plugins.frontend_builder import BUILDER_CONNECTION_KEY, FrontendBuilderController
from maxitor.core.plugins.plugin_tokens import PLUGIN_TOKENS_CONNECTION_KEY
from maxitor.core.plugins.schema_name import schema_name_of
from maxitor.core.plugins.storage.deploy_storage import DEPLOY_CONNECTION_KEY, DeployStorage
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from maxitor.core.plugins.storage.plugin_runtime_storage import PluginRuntimeStorage
from maxitor.core.plugins.storage.plugins_storage import PLUGINS_CONNECTION_KEY, PluginsStorage
from maxitor.core.plugins.storage.wheel_storage import WHEELS_CONNECTION_KEY, WheelStorage
from maxitor.core.plugins.wheel import read_wheel
from maxitor.core.presence.registry import PRESENCE_CONNECTION_KEY
from maxitor.core.settings import CoreSettings
from maxitor.core.storage.core_storage import CORE_CONNECTION_KEY, CoreStorage
from maxitor.plugin_installer.loop import INSTALLER, run_action
from maxitor.plugin_installer.process import add_wheel
from maxitor.plugin_installer.settings import InstallerSettings
from maxitor_plugin_sdk.events.intake_client import IntakeClient
from maxitor_plugin_sdk.events.sender import Sender
from maxitor_plugin_sdk.events.writer_handover import WriterHandover
from websockets.asyncio.client import connect

from aoa.action_machine.resources import PerCallConnection
from aoa.action_machine.resources.postgres import PostgresPool

from . import build, installation
from .optional_database import fresh_registry
from .reference_case import ReferenceCase, checked
from .reference_database import ReferenceHost, _check_role
from .reference_server import Core, listener, machine, selection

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


class RemovalCase(ReferenceCase):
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

    async def offer(self, name, path=None):
        """Publish the actual wheel and reuse only a verified frontend built for this exact digest."""
        if name in self.offers:
            return self.offers[name]
        path = path or self.paths[name]
        assert path.resolve().is_relative_to(self.root.resolve()) and not path.is_symlink()
        digest = build.digest(path)
        package = read_wheel(path.read_bytes(), expected_sha256=digest)
        passport = package.passport
        assert package.guarded_writes, name
        key = passport["name"]
        assert key == ("notes" if name == "notes_next" else name)
        image = await build.removal_image(self.root, path)
        settings = InstallerSettings(
            dsn=self.host.installer_dsn, wheel_store=self.folder / "store",
            runtime=self.host.runtime, extensions_dir=self.selection,
        )
        release = UUID(await add_wheel(path, settings))
        self.installer.alive()
        async with asyncio.timeout(60):
            while True:
                row = await self.host.admin.fetchrow(
                    """SELECT v.state,v.plugin_id,v.sha256,v.version,v.reason,p.passport_id,p.name
                       FROM plugin_version v JOIN plugin p ON p.id=v.plugin_id WHERE v.id=$1""", release,
                )
                if row and row["state"] != "draft":
                    break
                await asyncio.sleep(0.1)
        assert row["state"] == "active", (name, row["state"], row["reason"])
        assert (row["sha256"], row["version"], row["passport_id"], row["name"]) == (
            digest, passport["version"], passport["id"], key,
        )
        builder = FrontendBuilderController(self.folder / "builds")
        deploy = DeployStorage(connection_params=self.host.installer_dsn, selection_link=self.selection)
        await deploy.open()
        try:
            with (
                patch.object(builder, "ensure_builder", AsyncMock(return_value=False)),
                patch.object(builder, "build", AsyncMock(return_value=image)),
            ):
                done = await run_action(
                    machine(), {DEPLOY_CONNECTION_KEY: deploy, WHEELS_CONNECTION_KEY: self.store, BUILDER_CONNECTION_KEY: builder},
                    BuildFrontendAction(), BuildParams(version_id=str(release)),
                )
                assert done.state == "built"
        finally:
            await deploy.close()
        self.offers[name] = dict(
            names=key, passports=passport["id"], releases=release, digests=digest, plugins=row["plugin_id"],
            versions=passport["version"], schemas=schema_name_of(key, passport["version"]), wheels=path,
        )
        for peer in self.peers:
            peer.host.passports[key] = passport["id"]
        return self.offers[name]

    async def install(self, name, path=None, *, wait=True):
        info = await self.offer(name, path)
        key = info["names"]
        data = {"code": self.code, "passport_id": info["passports"]}
        preview = checked(await self.core_request("POST", "/api/v1/plugins/preview", json={**data, "operation": "install"}))
        response = await self.core_request("POST", "/api/v1/plugins/install", json={**data, "review": preview["review"]})
        assert checked(response)["state"] == "installing"
        identity = await self.host.admin.fetchval(
            """SELECT id FROM organization_plugin
               WHERE organization_id=$1 AND plugin_version_id=$2 AND state<>'removed'""",
            self.organization_id, info["releases"],
        )
        assert identity
        for field, value in info.items():
            getattr(self.host, field)[key] = value
        self.installations[key] = identity
        if wait:
            await self.wait(key, state="enabled")
        return identity

    async def wait(self, name="notes", *, state="removed", scan=True):
        if state == "removed" and scan:
            await self.scan()
        async with asyncio.timeout(75):
            while True:
                self.installer.alive()
                row = await self.host.admin.fetchrow(
                    """SELECT o.state,o.reason,o.plugin_version_id,v.sha256,v.database_user,v.service_key_hash
                       FROM organization_plugin o JOIN plugin_version v ON v.id=o.plugin_version_id
                       WHERE o.organization_id=$1 AND o.id=$2""",
                    self.organization_id, self.installations[name],
                )
                assert row
                if row["state"] == state:
                    break
                assert row["state"] != "failed", (name, row["reason"])
                await asyncio.sleep(0.1)
        assert row["plugin_version_id"] == self.releases[name] and row["sha256"] == self.host.digests[name]
        if state == "enabled":
            await self.attach_release(name, row)
        return row

    async def attach_release(self, name, row):
        schema = self.host.schemas[name]
        runtime = PluginRuntimeStorage(self.host.runtime, self.host.installer_dsn)
        environment = runtime.env_path(schema)
        assert not environment.is_symlink() and (environment.stat().st_mode & 0o077) == 0
        data = dict(line.split("=", 1) for line in environment.read_text().splitlines())
        self.host.secrets[name] = data["MAXITOR_PLUGIN_SERVICE_KEY"]
        assert hashlib.sha256(self.host.secrets[name].encode()).hexdigest() == row["service_key_hash"]
        path = self.host.wheels[name]
        package = read_wheel(path.read_bytes(), expected_sha256=self.host.digests[name])
        if "database" in package.passport:
            self.host.dsn[name] = data["MAXITOR_PLUGIN_DSN"]
            assert data["MAXITOR_PLUGIN_SCHEMA"] == schema and row["database_user"] == "plg_" + schema
            model = package.plugin_schema(include_receipts=True)
            await _check_role(self.host.dsn[name], schema, row["database_user"], model)
            self.host.roles[name] = row["database_user"]
            self.host.reference_roles[name] = model.reference_roles
            self.db[name] = await self.schema_connection(schema)
        else:
            assert not row["database_user"] and "MAXITOR_PLUGIN_DSN" not in data
        self.host.installers[name] = self.registry_installer
        release = self.releases[name]
        if release not in self.running:
            await self.host.admin.execute(
                """INSERT INTO plugin_process(id,plugin_version_id,kind,address,started_at,failures,updated_at)
                   VALUES ($1,$2,'backend','http://127.0.0.1:1',now(),0,now())""", uuid4(), release,
            )
            if name == "notes" or name.startswith("reference_"):
                await self.start(name)
            elif name == "dashboard":
                module = importlib.import_module("maxitor_dashboard.app")
                with patch.dict(os.environ, MAXITOR_GATEWAY_URL=self.origin):
                    app = module.create_app(jwks_url=self.origin + "/api/v1/jwks")
                guarded = DelegationGuard(app, name, str(release), self.origin)
                self.addresses[name] = await self.stack.enter_async_context(listener(guarded))
                await self.host.admin.execute(
                    "UPDATE plugin_process SET address=$1 WHERE plugin_version_id=$2 AND kind='backend'", self.addresses[name], release,
                )
            else:
                self.addresses[name] = "http://127.0.0.1:1"
            self.running[release] = self.addresses[name]
        else:
            self.addresses[name] = self.running[release]

    async def schema_connection(self, schema):
        db = await asyncpg.connect(
            self.db_info["postgres"], server_settings={"search_path": f'"{schema}",organization,extensions'},
        )
        self.stack.push_async_callback(db.close)
        assert await db.fetchval("SELECT current_schema()") == schema
        return db

    async def review(self, name="notes", *, actor="admin"):
        data = dict(code=self.code, passport_id=self.host.passports[name], installation_id=str(self.installations[name]), operation="remove")
        return checked(await self.core_request("POST", "/api/v1/plugins/preview", actor=actor, json=data))

    async def confirm(self, plan, name="notes", *, actor="admin", typed=None):
        data = dict(
            code=self.code, passport_id=self.host.passports[name], installation_id=plan["removal"]["installation_id"],
            name=name if typed is None else typed, review=plan["review"],
        )
        return await self.core_request("POST", "/api/v1/plugins/remove", actor=actor, json=data)

    async def scan(self):
        await self.installer.scan()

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

    async def upgrade_notes(self):
        """Use the private handover operation, retaining the original deployment for the other tenant."""
        from maxitor.core.plugins.actions.controlled_handover_action import ControlledHandoverAction, HandoverParams
        from maxitor.plugin_installer.handover import HandoverController, ReferenceBackend, reference_transfer

        stage = self.peers[2]
        self.identical_sources = build.identical_notes_sources(self.root, self.host.wheels["notes"], self.paths["notes_next"])
        await stage.host.install("notes_next")
        previous, target = self.releases["notes"], stage.releases["notes"]
        assert self.beta.releases["notes"] == previous != target
        proposal = HandoverParams(
            organization=self.organization_id, installation=self.installations["notes"], source=previous, target=target,
            digest=stage.host.digests["notes"],
        )
        executor = machine()
        runtime = PluginRuntimeStorage(self.host.runtime, self.host.installer_dsn)
        services = [
            ReferenceBackend(executor, runtime, peer.host.schemas["notes"], peer.releases["notes"], peer.host.digests["notes"])
            for peer in (self, stage)
        ]
        async with IntakeClient(self.origin, self.host.secrets["notes"]) as client:
            sender = Sender(f"{self.host.passports['notes']}/{previous}", client)
            control = HandoverController(
                proposal, sender.owner, WriterHandover(sender), 10,
                references=reference_transfer(uuid4(), *services), current_approval=self.host.registry.journal_access,
            )
            outcome = await executor.run(
                INSTALLER, ControlledHandoverAction(), proposal,
                {REGISTRY: self.registry_installer, INTAKE: self.intake, "handover": control},
            )
        assert outcome.switched, outcome.blocked
        for field in ("schemas", "roles", "releases", "versions", "digests", "wheels", "secrets", "dsn", "db"):
            getattr(self.host, field)["notes"] = getattr(stage.host, field)["notes"]
        self.addresses["notes"] = stage.addresses["notes"]
        await self.actor_headers()
        return target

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
