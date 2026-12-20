"""Install the same reviewed wheels on one cluster or on two independent PostgreSQL clusters."""

import hashlib
import json
import secrets
from contextlib import AsyncExitStack, asynccontextmanager
from importlib.resources import files
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID, uuid4

import asyncpg
from events_host import BIRCH, ORG
from fixtures_events import BEGIN
from maxitor.core.plugins.actions.check_version_action import inspect
from maxitor.core.plugins.core_keys import core_keys
from maxitor.core.plugins.ddl import build_statements
from maxitor.core.plugins.schema_name import schema_name_of
from maxitor.core.plugins.scram import scram_verifier
from maxitor.core.plugins.storage.plugin_registry_storage import PluginRegistryStorage
from maxitor.core.plugins.storage.plugin_runtime_storage import PluginRuntimeStorage
from maxitor.core.plugins.wheel import read_wheel
from maxitor_plugin_sdk.plugin_schema import reference_layout, reference_permissions

from .installation import isolated, owned
from .optional_database import fresh_registry


async def _consumer_cluster(stack, state, group):
    """Only the installer and extension prerequisites live in B. No core migrations or membership tables."""
    _, address = stack.enter_context(isolated(state, group))
    dsn = address + "/postgres"
    db = await asyncpg.connect(dsn)
    try:
        password = secrets.token_hex(24)
        script = files("maxitor.core").joinpath("bootstrap.sql").read_text()
        await db.execute(script.replace(":'installer_password'", f"'{password}'").replace(":'core_password'", f"'{secrets.token_hex(24)}'"))
        assert await db.fetchval("SELECT to_regclass('organization.user') IS NULL AND to_regclass('plugins.plugin') IS NULL")
        system = await db.fetchval("SELECT system_identifier FROM pg_control_system()")
    finally:
        await db.close()
    return dict(postgres=dsn, installer=f"postgresql://maxitor_installer:{password}@" + dsn.split("@")[1], system=system)


async def _check_role(dsn, schema, user, model):
    """Check the actual version login and column privileges, including every cost variant."""
    conn = await asyncpg.connect(dsn)
    try:
        assert await conn.fetchval(
            """SELECT current_user::text=$1 AND current_schema()::text=$2
                   AND NOT has_schema_privilege(current_schema(),'CREATE')
                   AND NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname=current_user AND (rolsuper OR rolcreaterole))""",
            user, schema,
        )
        foreign = await conn.fetchval(
            """SELECT EXISTS(SELECT FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                  WHERE c.relkind IN ('r','p') AND n.nspname<>current_schema()
                    AND n.nspname NOT IN ('information_schema','extensions') AND n.nspname NOT LIKE 'pg_%'
                    AND has_schema_privilege(n.oid,'USAGE') AND (
                        has_any_column_privilege(c.oid,'SELECT, INSERT, UPDATE') OR has_table_privilege(c.oid,'DELETE, TRUNCATE')
                    ))""",
        )
        assert not foreign, "a version role can access foreign rows"
        rows = await conn.fetch(
            """SELECT c.relname, array_agg(a.attname::text ORDER BY a.attnum) AS fields,
                      bool_and(has_column_privilege(c.oid,a.attnum,'SELECT')) AS readable,
                      bool_and(has_column_privilege(c.oid,a.attnum,'INSERT')) AS writable,
                      bool_or(has_column_privilege(c.oid,a.attnum,'INSERT')) AS partial_write,
                      bool_or(has_table_privilege(c.oid,'DELETE')) AS removable,
                      array_agg(a.attname::text) FILTER (WHERE has_column_privilege(c.oid,a.attnum,'UPDATE')) AS mutable
                 FROM pg_class c JOIN pg_namespace n ON c.relnamespace=n.oid
                 JOIN pg_attribute a ON a.attrelid=c.oid AND a.attnum>0 AND NOT a.attisdropped
                WHERE n.nspname=current_schema() AND c.relkind='r' GROUP BY c.relname""",
        )
        columns = reference_layout(model.reference_roles)
        tables = {r["relname"]: r for r in rows}
        for table, insert, mutable in reference_permissions(model.reference_roles):
            row = tables[table]
            assert tuple(row["fields"]) == columns[table]
            assert row["readable"] and row["writable"] == row["partial_write"] == insert and not row["removable"]
            assert set(row["mutable"] or ()) == set(mutable)
        assert all(table.name in tables for table in model.tables)
    finally:
        await conn.close()


class _Deployments:
    """Each wheel is deployed once. Organization selections retain independent IDs and history."""

    def __init__(self, root, stack, main, secondary, admin, registry, runtime):
        self.root, self.stack, self.main, self.secondary = root, stack, main, secondary
        self.admin, self.registry, self.runtime = admin, registry, runtime
        self.packages = {}
        self.accounts = {name: UUID(main[name]) for name in ("admin", "member")}
        self.installer = {}
        self.manifest = json.loads((root / "references/manifest.json").read_bytes())
        assert self.manifest["stand"] == owned(root)["id"]

    async def prepare(self, name, path=None):
        if path is None:
            entry = self.manifest["notes"] if name == "notes" else self.manifest["releases"][name.removeprefix("reference_")]
            path = self.root / entry["wheel"]
            digest = entry["sha256"]
        else:
            entry = None
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
        assert path.resolve().is_relative_to(self.root.resolve()) and not path.is_symlink()
        if name in self.packages:
            assert self.packages[name]["digests"] == digest
            return self.packages[name]
        wheel = read_wheel(path.read_bytes(), expected_sha256=digest)
        doc, nodes = inspect(wheel)
        if entry:
            assert (entry["id"], entry["version"]) == (doc["id"], doc["version"])
        schema = schema_name_of(doc["name"], doc["version"])
        role = "plg_" + schema
        secret, password = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        model = wheel.plugin_schema(include_receipts=True)
        keys = core_keys(wheel.file(doc["database"].get("foreign_keys")), model)
        cluster = self.main if name == "notes" else self.secondary
        if name != "notes":
            assert not keys, "consumer wheel must remain independent of core foreign keys"
        store = self.installer[cluster["installer"]]
        async with store.transaction():
            await store.build_version(schema, role, scram_verifier(password), model, keys)
        runtime = PluginRuntimeStorage(self.runtime, cluster["installer"])
        runtime.write_env(schema, role, password, secret)
        dsn = f"postgresql://{role}:{password}@" + cluster["postgres"].split("@")[1]
        await _check_role(dsn, schema, role, model)
        db = await asyncpg.connect(cluster["postgres"], server_settings={"search_path": f"{schema},organization,extensions"})
        self.stack.push_async_callback(db.close)
        assert await db.fetchval("SELECT system_identifier FROM pg_control_system()") == cluster["system"]
        assert await db.fetchval("SELECT current_schema()") == schema
        prior = self.packages.get(doc["name"])
        if prior:
            assert prior["passports"] == doc["id"] and prior["versions"] != doc["version"]
        plugin, release = prior["plugins"] if prior else uuid4(), uuid4()
        address = f"http://127.0.0.1:{8040 + len(self.packages)}"
        async with self.registry.transaction():
            if not prior:
                await self.registry.insert("plugin", dict(
                    id=str(plugin), passport_id=doc["id"], name=doc["name"], title=doc["title"], description=doc["description"],
                    state="listed", owner_organization_id=None, created_at=BEGIN, updated_at=None,
                ), BEGIN, None, "ListReferenceFixture")
            await self.registry.insert("plugin_version", dict(
                id=str(release), plugin_id=str(plugin), version=doc["version"], state="draft", sha256=digest,
                purl=f"pkg:generic/{wheel.dist_name}@{doc['version']}?checksum=sha256:{digest}",
                service_key_hash=hashlib.sha256(secret.encode()).hexdigest(), schema_name=schema,
                database_user=role, deployed_at=BEGIN, created_at=BEGIN,
            ), BEGIN, None, "ListReferenceFixture")
        publisher = self.installer[self.main["installer"]]
        async with publisher.transaction():
            await publisher.publish_release(
                {"id": str(release), "plugin_id": str(plugin)}, str(plugin), wheel, nodes, "ReviewReferenceFixture",
            )
        await self.admin.execute(
            """INSERT INTO plugin_process(id,plugin_version_id,kind,address,started_at,failures,updated_at)
               VALUES ($1,$2,'backend',$3,$4,0,$4)""", uuid4(), release, address, BEGIN,
        )
        self.packages[name] = dict(
            plugins=plugin, releases=release, secrets=secret, passports=doc["id"], names=doc["name"],
            versions=doc["version"], addresses=address, schemas=schema, dsn=dsn, db=db, digests=digest, wheels=path,
            roles=role, reference_roles=model.reference_roles, installers=store,
            ddl=hashlib.sha256("\n".join(build_statements(model)).encode()).hexdigest(), systems=cluster["system"],
        )
        return self.packages[name]


class ReferenceHost:
    """Public fixture facts are organization scoped. DSNs never enter the report."""

    def __init__(self, deployments, organization_id, code):
        self._deployments = deployments
        self.root, self.runtime = deployments.root, deployments.runtime
        self.split = deployments.main is not deployments.secondary
        self.registry_dsn, self.installer_dsn = deployments.main["app"], deployments.main["installer"]
        self.registry, self.admin = deployments.registry, deployments.admin
        self.organization_id, self.organization_code = organization_id, code
        self.other_organization_id = UUID(BIRCH)
        self.accounts = deployments.accounts
        self.users, self.installations = {}, {}
        self.plugins, self.releases, self.secrets, self.passports, self.names = {}, {}, {}, {}, {}
        self.addresses, self.schemas, self.dsn, self.db, self.digests, self.wheels = {}, {}, {}, {}, {}, {}
        self.roles, self.reference_roles, self.installers, self.ddl, self.systems, self.versions = {}, {}, {}, {}, {}, {}
        self._other = None

    def for_other(self):
        assert self._other is not None
        return self._other

    async def _actors(self):
        for role, account in self.accounts.items():
            self.users[role] = await self.admin.fetchval(
                'SELECT id FROM "user" WHERE organization_id=$1 AND account_id=$2', self.organization_id, account,
            )
            assert self.users[role]
        await self.admin.execute(
            """INSERT INTO organization_versions
                (organization_id,valid_from_at,operation,name,code,created_by,created_at,who_may_invite)
                SELECT id,created_at,'Fixture',name,code,created_by,created_at,who_may_invite FROM organization WHERE id=$1""",
            self.organization_id,
        )

    async def install(self, name, path=None):
        if name in self.installations:
            return
        release = await self._deployments.prepare(name, path)
        for field, value in release.items():
            getattr(self, field)[name] = value
        org, identity = str(self.organization_id), uuid4()
        installer = self.installers[name]
        async with self.registry.transaction():
            await self.registry.deployment_guard(organization=org)
            at = await self.registry.organization_lock(org)
            await self.registry.insert("organization_plugin", dict(
                id=str(identity), organization_id=org, plugin_id=str(self.plugins[name]), plugin_version_id=str(self.releases[name]),
                state="enabled", reason=None, installed_by=str(self.users["admin"]), created_at=at, updated_at=None,
            ), at, None, "SelectReferenceFixture")
            async with installer.transaction():
                await installer.activate_references(self.schemas[name], self.reference_roles[name], org, str(identity), at)
        self.installations[name] = identity

    async def install_calendar(self):
        for host in (self, self.for_other()):
            await host.install("reference_calendar")

    async def candidate(self, name, path):
        """Review a second version of the same fixture without selecting it."""
        package = await self._deployments.prepare(name + "_candidate", path)
        assert self.plugins[name] == package["plugins"] and package["releases"] != self.releases[name]
        return package

    async def organization(self, code):
        """Create an empty tenant with independent memberships for both fixture accounts."""
        org = uuid4()
        async with self.admin.transaction():
            await self.admin.execute(
                """INSERT INTO organization(id,name,code,created_by,created_at,who_may_invite)
                   VALUES ($1,$2,$2,$3,$4,'any_user')""", org, code, self.accounts["admin"], BEGIN,
            )
            for key, actor in self.accounts.items():
                await self.admin.execute(
                    """INSERT INTO "user"(organization_id,id,account_id,name,is_admin,status,created_at)
                       VALUES($1,$2,$3,$4,$5,'active',$6)""", org, uuid4(), actor, key, key == "admin", BEGIN,
                )
            await self.admin.execute(
                """INSERT INTO user_versions(organization_id,id,valid_from_at,operation,account_id,name,is_admin,status,created_at)
                   SELECT organization_id,id,created_at,'Fixture',account_id,name,is_admin,status,created_at
                   FROM "user" WHERE organization_id=$1""", org,
            )
        host = ReferenceHost(self._deployments, org, code)
        await host._actors()
        return host

    async def variants(self, paths: dict[str, Path], *, count: int, workers: int, contested: bool):
        """A new organization for each measurement, sharing only previously deployed immutable releases."""
        assert count in (1, 32) and workers in (1, 16) and len(paths) >= count
        host = await self.organization(f"load-{count}-{workers}-{int(contested)}-{uuid4().hex[:8]}")
        await host.install("notes")
        for name, path in sorted(paths.items())[:count]:
            await host.install(name, path)
            assert host.ddl[name] == self.ddl["reference_tasks"]
        assert len(set(host.installations.values())) == count + 1
        assert len(set(host.secrets.values())) == count + 1
        return host


@asynccontextmanager
async def layout(root, state, split):
    """Create isolated A and optionally B. Only A receives membership, Notes and the registry."""
    group = "refs-" + secrets.token_hex(5)
    async with fresh_registry(root, state, group) as (main, admin, _), AsyncExitStack() as stack:
        main["system"] = await admin.fetchval("SELECT system_identifier FROM pg_control_system()")
        secondary = await _consumer_cluster(stack, state, group + "-consumers") if split else main
        assert (main["system"] != secondary["system"]) == split
        registry = PluginRegistryStorage(connection_params=main["app"])
        await registry.open()
        stack.push_async_callback(registry.close)
        runtime = Path(stack.enter_context(TemporaryDirectory(prefix="reference-runtime-", dir=root)))
        deployments = _Deployments(root, stack, main, secondary, admin, registry, runtime)
        for dsn in {main["installer"], secondary["installer"]}:
            store = PluginRegistryStorage(connection_params=dsn)
            await store.open()
            stack.push_async_callback(store.close)
            deployments.installer[dsn] = store
        atlas, birch = ReferenceHost(deployments, UUID(ORG), "atlas"), ReferenceHost(deployments, UUID(BIRCH), "birch")
        atlas._other, birch._other = birch, atlas
        birch.other_organization_id = atlas.organization_id
        for host in (atlas, birch):
            await host._actors()
            for name in ("notes", "reference_tasks", "reference_projects"):
                await host.install(name)
        assert atlas.releases == birch.releases
        assert set(atlas.installations.values()).isdisjoint(birch.installations.values())
        yield atlas
