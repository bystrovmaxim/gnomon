"""Exercise the removal registry with real logins in disposable PostgreSQL 16 clusters."""

import asyncio
import hashlib
import secrets
import sys
from argparse import ArgumentParser
from contextlib import AsyncExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import asyncpg
import pytest
from maxitor.core.migrate import FOLDERS, MIGRATIONS
from maxitor.core.schemas import CoreSchemas

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.events_host.installation import claim, isolated, local_only
from tests.removal_registry_batches import check_batches
from tests.removal_registry_layout import check_layout
from tests.removal_registry_sessions import check_recipient_history, check_session
from tests.removal_registry_workers import check_workers

BASELINE = "e827482a0d6d22fbf7f13a641eb76f9c4b658962b188dd6eb74c4499ab66a106"
MIGRATION = MIGRATIONS / "plugins/0016_plugin_removal.sql"


async def seed(core):
    """Two releases, a handover, a legacy Drop and an unverified removal in another organization."""
    actor, account, plugin, old, current, alpha, beta, installation, held = (uuid4() for _ in range(9))
    async with core.transaction():
        await core.execute(
            """INSERT INTO account(id,name,email,policy_version,policy_accepted_at,policy_accepted_ip,created_at)
               VALUES($1,'Admin','removal@example.org',1,now(),'127.0.0.1',now())""", account,
        )
        for org, code in ((alpha, "alpha"), (beta, "beta")):
            await core.execute(
                """INSERT INTO organization(id,name,code,created_by,created_at,who_may_invite)
                   VALUES($1,$2,$2,$3,now(),'administrators')""", org, code, account,
            )
            await core.execute(
                """INSERT INTO "user"(organization_id,id,account_id,name,is_admin,status,created_at)
                   VALUES($1,$2,$3,'Admin',true,'active',now())""", org, actor, account,
            )
        await core.execute(
            """INSERT INTO plugin(id,passport_id,name,title,description,state,created_at)
               VALUES($1,'org.removal','removal','Removal','Test','listed',now())""", plugin,
        )
        for release, version, login in ((old, "1.0.0", "plg_old"), (current, "2.0.0", "plg_current")):
            await core.execute(
                """INSERT INTO plugin_version(id,plugin_id,version,purl,sha256,state,created_at,
                                              schema_name,database_user,deployed_at)
                   VALUES($1,$2,$3,'pkg:generic/removal',repeat('a',64),'active',now(),$4,$4,now())""",
                release, plugin, version, login,
            )
        for org, identity, state in ((alpha, uuid4(), "removed"), (alpha, installation, "enabled"), (beta, held, "removing")):
            await core.execute(
                """INSERT INTO organization_plugin(organization_id,id,plugin_id,plugin_version_id,
                                                   state,installed_by,created_at)
                   VALUES($1,$2,$3,$4,$5,$6,now())""", org, identity, plugin, current, state, actor,
            )
        await core.execute(
            """INSERT INTO organization_plugin_versions
               (organization_id,id,valid_from_at,valid_to_at,operation,plugin_id,plugin_version_id,state,installed_by,created_at)
               VALUES ($1,$2,now()-interval '1 hour',now(),'install',$3,$4,'enabled',$6,now()),
                      ($1,$2,now(),NULL,'handover',$3,$5,'enabled',$6,now())""",
            alpha, installation, plugin, old, current, actor,
        )
    return alpha, beta, installation, old, current


async def bootstrap_roles(admin, cluster):
    assert 160000 <= int(await admin.fetchval("SHOW server_version_num")) < 170000
    bootstrap = (MIGRATIONS.parent / "bootstrap.sql").read_text()
    urls = {}
    for role in ("core", "installer", "current", "old"):
        login = ("maxitor_" if role in ("core", "installer") else "plg_") + role
        password = secrets.token_hex(24)
        urls[role] = f"postgresql://{login}:{password}@" + cluster.split("@")[1] + "/postgres"
        if role in ("core", "installer"):
            bootstrap = bootstrap.replace(f":'{role}_password'", f"'{password}'")
        else:
            bootstrap += f"\nCREATE ROLE {login} LOGIN PASSWORD '{password}' IN ROLE maxitor_plugin;"
    await admin.execute(bootstrap)
    return urls


async def migrate(admin, core, installer, upgrade):
    """Apply 0016 to fresh schemas or a populated 0015 installation with custom schema names."""
    schemas = CoreSchemas()
    for conn in (core, installer):
        await conn.execute(f"SET search_path TO {schemas.search_path('plugins')}")
    for folder in FOLDERS:
        for path in sorted((MIGRATIONS / folder).glob("*.sql")):
            if path == MIGRATION:
                continue
            async with core.transaction():
                await core.execute(f"SET LOCAL search_path TO {schemas.search_path(folder)}")
                await core.execute(path.read_text())
    if upgrade:
        keys = await seed(core)
        snapshot = await core.fetch("SELECT * FROM organization_plugin ORDER BY id")
        # The historical bootstrap grants use the original names. Rename the populated 0015 database.
        await admin.execute("ALTER SCHEMA plugins RENAME TO catalog_94")
        await admin.execute("ALTER SCHEMA organization RENAME TO teams_94")
        await admin.execute("ALTER ROLE maxitor_installer SET search_path TO catalog_94,teams_94,extensions")
        schemas = CoreSchemas(plugins="catalog_94", organization="teams_94")
        for conn in (core, installer):
            await conn.execute(f"SET search_path TO {schemas.search_path('plugins')}")
    async with core.transaction():
        await core.execute(f"SET LOCAL search_path TO {schemas.search_path('plugins')}")
        await core.execute(MIGRATION.read_text())
    if upgrade:
        assert await core.fetch("SELECT * FROM organization_plugin ORDER BY id") == snapshot
    else:
        keys = await seed(core)
    return schemas, keys


async def check_scope_permissions(core, installer, alpha, beta, installation, old, current):
    insert = """INSERT INTO plugin_removal_scopes
                (id,organization_id,organization_plugin_id,plugin_version_id,wheel_digest,layout_digest,created_at)
                VALUES(gen_random_uuid(),$1,$2,$3,repeat('a',64),repeat('b',64),now())"""
    with pytest.raises(asyncpg.ForeignKeyViolationError):
        await core.execute(insert, beta, installation, current)
    with pytest.raises(asyncpg.InsufficientPrivilegeError):
        await installer.execute(insert, alpha, installation, old)
    for release in (old, current):
        await core.execute(insert, alpha, installation, release)
    with pytest.raises(asyncpg.UniqueViolationError):
        await core.execute(insert, alpha, installation, old)
    assert await installer.fetchval("SELECT count(*) FROM plugin_removal_scopes") == 2
    for conn in (core, installer):
        with pytest.raises(asyncpg.InsufficientPrivilegeError):
            await conn.execute("DELETE FROM plugin_removal_scopes")


async def exercise(cluster, upgrade, *, batch=False, worker=False):
    async with AsyncExitStack() as stack:
        async def connect(url):
            connection = await asyncpg.connect(url)
            stack.push_async_callback(connection.close)
            return connection

        admin = await connect(cluster + "/postgres")
        urls = await bootstrap_roles(admin, cluster)
        core = await connect(urls["core"])
        installer = await connect(urls["installer"])
        schemas, keys = await migrate(admin, core, installer, upgrade)
        alpha, beta, installation, old, current = keys
        if worker:
            await check_workers(core, installer, admin, urls, schemas, alpha, beta)
            return
        if batch:
            await check_batches(core, installer, urls["installer"], schemas, alpha, beta)
            return
        assert await installer.fetchval("SELECT count(*) FROM plugin_removal_scopes") == 0
        writers = [await connect(urls["current"]) for _ in range(5)]
        await check_session(core, urls["core"], schemas, alpha, beta, installation, writers)
        await check_recipient_history(urls["core"], schemas, alpha, installation, old, current)
        await check_scope_permissions(core, installer, alpha, beta, installation, old, current)
        for role in ("old", "current"):
            plugin = await connect(urls[role])
            await plugin.execute(f"SET search_path TO {schemas.organization}")
            with pytest.raises(asyncpg.InsufficientPrivilegeError):
                await plugin.fetch(f"SELECT * FROM {schemas.plugins}.organization_plugin")
            query = "SELECT * FROM plugin_write_selection($1)"
            assert not await plugin.fetch(query, beta)
            rows = await plugin.fetch(query, alpha)
            if role == "old":
                assert not rows
            else:
                first = await core.fetchval("SELECT min(valid_from_at) FROM organization_plugin_versions WHERE id=$1", installation)
                assert [tuple(row) for row in rows] == [(installation, current, "enabled", first)]
                await core.execute("UPDATE organization_plugin SET state='removing' WHERE id=$1", installation)
                assert not await plugin.fetch(query, alpha)
        await check_layout(core, installer, urls["installer"], schemas, alpha, beta, installation, old, current)


async def main():
    parser = ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--batch", action="store_true", help="Run only the isolated physical batch and query plan case")
    selection.add_argument("--worker", action="store_true", help="Run only the installer competition and recovery case")
    args = parser.parse_args()
    local_only()
    previous = sorted(p for p in MIGRATION.parent.glob("*.sql") if p.name < "0016_")
    assert hashlib.sha256(b"".join(p.read_bytes() for p in previous)).hexdigest() == BASELINE
    assert MIGRATION.is_file(), MIGRATION.name
    with TemporaryDirectory() as directory:
        state = claim(Path(directory))
        if args.batch or args.worker:
            mode = "batch" if args.batch else "worker"
            with isolated(state, mode) as (_, url):
                await exercise(url, False, batch=args.batch, worker=args.worker)
            print(f"{mode} removal registry passed")
            return
        for mode in ("fresh", "upgrade"):
            with isolated(state, mode) as (_, url):
                await exercise(url, mode == "upgrade")
            print(f"{mode} removal registry passed")


if __name__ == "__main__":
    asyncio.run(main())
