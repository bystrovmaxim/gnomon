"""Publish, install and transfer the private releases used by the removal scenarios."""

import asyncio
import hashlib
import importlib
import os
from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4

import asyncpg
from maxitor.core.extensions.event_intake import INTAKE
from maxitor.core.plugins.actions.build_frontend_action import BuildFrontendAction, BuildParams
from maxitor.core.plugins.delegation_guard import DelegationGuard
from maxitor.core.plugins.frontend_builder import BUILDER_CONNECTION_KEY, FrontendBuilderController
from maxitor.core.plugins.schema_name import schema_name_of
from maxitor.core.plugins.storage.deploy_storage import DEPLOY_CONNECTION_KEY, DeployStorage
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY
from maxitor.core.plugins.storage.plugin_runtime_storage import PluginRuntimeStorage
from maxitor.core.plugins.storage.wheel_storage import WHEELS_CONNECTION_KEY
from maxitor.core.plugins.wheel import read_wheel
from maxitor.plugin_installer.loop import INSTALLER, run_action
from maxitor.plugin_installer.process import add_wheel
from maxitor.plugin_installer.settings import InstallerSettings
from maxitor_plugin_sdk.events.intake_client import IntakeClient
from maxitor_plugin_sdk.events.sender import Sender
from maxitor_plugin_sdk.events.writer_handover import WriterHandover

from . import build
from .reference_case import ReferenceCase, checked
from .reference_database import _check_role
from .reference_server import listener, machine


class RemovalDeployment(ReferenceCase):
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

    async def scan(self):
        await self.installer.scan()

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
