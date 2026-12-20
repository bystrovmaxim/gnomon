"""Check fresh and populated PostgreSQL 16 with production migrations, installer, clock and logins."""

import asyncio
import hashlib
import secrets
import sys
from contextlib import AsyncExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import asyncpg
from maxitor.core.plugins.scram import scram_verifier
from maxitor.core.plugins.storage.plugin_registry_storage import PluginRegistryStorage
from maxitor.core.schemas import CoreSchemas
from maxitor_plugin_sdk.plugin_schema import parse_plugin_schema, with_receipts, with_references

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.events_host.installation import claim, isolated, local_only

CORE = Path(__file__).resolve().parents[1] / "maxitor/core"
PREVIOUS_MIGRATIONS = "sha256:28df055ace8a3c3a92986c7f55d493c21e89183642195d0f1fcadf81583da5c9"
BUSINESS = """schema: 1
tables:
  entries:
    description: Published records.
    columns:
      title: {type: text, nullable: false, description: Title visible to authorized readers.}
"""


async def check_migrations(app, populated: bool):
    """Upgrade a clean database or preserve an existing release byte for byte."""
    migrations = CORE / "migrations"
    old = [p for p in sorted((migrations / "plugins").glob("*.sql")) if p.name < "0015_"]
    digest = hashlib.sha256(b"".join(p.read_bytes() for p in old))
    assert f"{digest.name}:{digest.hexdigest()}" == PREVIOUS_MIGRATIONS
    before = None
    for folder in ("platform", "organization", "plugins"):
        for path in sorted((migrations / folder).glob("*.sql")):
            async with app.transaction():
                await app.execute(f"SET LOCAL search_path TO {CoreSchemas().search_path(folder)}")
                if populated and path.name.startswith("0015_"):
                    await app.execute("""INSERT INTO plugin(id, passport_id, name, title, description, state, created_at)
                        VALUES(gen_random_uuid(),'org.legacy','legacy','Legacy','Legacy','listed',now());
                        INSERT INTO plugin_version(id,plugin_id,version,purl,sha256,state,created_at)
                        SELECT gen_random_uuid(),id,'1.0.0','pkg:generic/legacy',repeat('a',64),'active',now() FROM plugin""")
                    before = await app.fetchval("SELECT to_jsonb(v) FROM plugin_version v")
                await app.execute(path.read_text())
    if populated:
        assert before is not None
        assert before == await app.fetchval("SELECT to_jsonb(v) FROM plugin_version v")


async def check_registry_grants(app, installer):
    """Only the installer can append declarations and neither login can rewrite them."""
    for table in ("plugin_reference_targets", "plugin_reference_uses", "plugin_reference_target_versions",
                  "plugin_reference_use_versions"):
        for role, expected in ((app, [True, False, False, False]), (installer, [True, True, False, False])):
            assert [await role.fetchval("SELECT has_table_privilege($1,$2)", f"plugins.{table}", verb)
                    for verb in ("SELECT", "INSERT", "UPDATE", "DELETE")] == expected


async def check_runtime_restrictions(login):
    """The version login cannot bypass the admission gate or modify another schema."""
    for statement in (
        "SELECT * FROM reference_b.reference_targets", "SELECT * FROM plugins.plugin_reference_targets",
        "DELETE FROM reference_targets", "UPDATE reference_targets SET target_key='other'",
        "UPDATE reference_admissions SET reference_admission_state='open'",
        "DELETE FROM reference_decisions", "UPDATE reference_step_codes SET is_obsolete=true",
    ):
        try:
            await login.execute(statement)
        except asyncpg.InsufficientPrivilegeError:
            continue
        raise AssertionError(statement)


async def check(cluster: str, populated: bool):
    async with AsyncExitStack() as stack:
        async def connect(url):
            conn = await asyncpg.connect(url)
            stack.push_async_callback(conn.close)
            return conn

        admin = await connect(cluster + "/postgres")
        assert 160000 <= int(await admin.fetchval("SHOW server_version_num")) < 170000
        bootstrap = (CORE / "bootstrap.sql").read_text()
        urls = {}
        for role in ("core", "installer"):
            password = secrets.token_hex(24)
            urls[role] = f"postgresql://maxitor_{role}:{password}@" + cluster.split("@")[1] + "/postgres"
            bootstrap = bootstrap.replace(f":'{role}_password'", f"'{password}'")
        await admin.execute(bootstrap)
        app = await connect(urls["core"])
        await check_migrations(app, populated)
        installer = await connect(urls["installer"])
        await check_registry_grants(app, installer)
        store = PluginRegistryStorage(connection_params=urls["installer"])
        await store.open()
        stack.push_async_callback(store.close)
        schema = with_receipts(with_references(parse_plugin_schema(BUSINESS), {"version": 1, "targets": ["item"]}))
        password = secrets.token_hex(24)
        verifier = scram_verifier(password)
        try:
            async with store.transaction():
                await store.build_version("failed_build", "plg_failed_build", verifier, schema, ())
                raise RuntimeError("abort before activation")
        except RuntimeError as exc:
            assert str(exc) == "abort before activation"
        assert await admin.fetchval("SELECT to_regnamespace('failed_build')") is None
        assert not await admin.fetchval("SELECT 1 FROM pg_roles WHERE rolname='plg_failed_build'")
        tenants = [uuid4(), uuid4()]
        installation, target = uuid4(), uuid4()
        async with store.transaction():
            await store.build_version("reference_a", "plg_reference_a", verifier, schema, ())
            await store.build_version("reference_b", "plg_reference_b", verifier, schema, ())
        login = await connect(f"postgresql://plg_reference_a:{password}@" + cluster.split("@")[1] + "/postgres")
        assert await login.fetchval("SELECT current_user") == "plg_reference_a"
        assert await login.fetchval("SELECT to_regclass('reference_targets')") is not None
        for tenant in tenants:
            async with store.transaction():
                timestamp = await store.organization_lock(str(tenant))
                await store.activate_references("reference_a", schema.reference_roles, str(tenant), str(installation), timestamp)
            row = await login.fetchrow("SELECT * FROM reference_admissions WHERE organization_id=$1", tenant)
            assert row["reference_admission_state"] == "open" and row["created_at"] == timestamp
            await login.execute("""INSERT INTO reference_targets
                (organization_id,id,owner_organization_plugin_id,target_type,target_key,created_at)
                VALUES($1,$2,$3,'item','team/7',$4)""", tenant, target, installation, timestamp)
        assert await login.fetchval("SELECT count(*) FROM reference_targets WHERE id=$1", target) == 2
        await login.execute("UPDATE reference_targets SET closed_at=clock_timestamp() WHERE organization_id=$1", tenants[0])
        assert not await login.fetchval("SELECT closed_at FROM reference_targets WHERE organization_id=$1", tenants[1])
        await check_runtime_restrictions(login)
        await installer.execute("DROP TABLE reference_b.reference_repair_attempts")
        try:
            async with store.transaction():
                await store.activate_references("reference_b", schema.reference_roles, str(tenants[0]), str(installation), timestamp)
        except ValueError as exc:
            assert "layout" in str(exc)
        else:
            raise AssertionError("the partial installation was admitted")
        assert not await installer.fetchval("SELECT count(*) FROM reference_b.reference_admissions")


async def main():
    local_only()
    with TemporaryDirectory() as directory:
        state = claim(Path(directory))
        for populated in (False, True):
            with isolated(state, "upgrade" if populated else "fresh") as (_, url):
                await check(url, populated)
            print("populated upgrade passed" if populated else "fresh installation passed")


if __name__ == "__main__":
    asyncio.run(main())
