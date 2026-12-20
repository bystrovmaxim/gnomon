"""Private schema and real registry roles for an owned events stand."""

import hashlib
import secrets
from contextlib import asynccontextmanager
from importlib.resources import files
from uuid import uuid4

import asyncpg
from events_host import BIRCH, ORG
from fixtures_events import BEGIN
from maxitor.core.schemas import CoreSchemas

from .installation import isolated
from .scenario import database


async def _schema(db, *, previous=False, upgrade=False):
    connection = await asyncpg.connect(db["app"])
    try:
        for folder in ("platform", "organization", "plugins"):
            scripts = files("maxitor.core").joinpath("migrations", folder)
            for path in sorted(scripts.iterdir(), key=lambda file: file.name):
                if not path.name.endswith(".sql"):
                    continue
                # Delay only the event-period migration. The pinned wheels also declare independent reference roles.
                new = folder == "plugins" and path.name.startswith("0014_")
                if (previous and new) or (upgrade and not new):
                    continue
                async with connection.transaction():
                    await connection.execute(f"SET LOCAL search_path = {CoreSchemas().search_path(folder)}")
                    await connection.execute(path.read_text())
    finally:
        await connection.close()


async def _migrate(db, admin, *, previous):
    core = files("maxitor.core")
    passwords = {role: secrets.token_hex(24) for role in ("app", "installer", "ext_events")}
    bootstrap = core.joinpath("bootstrap.sql").read_text()
    for key, value in (("core", "app"), ("installer", "installer")):
        bootstrap = bootstrap.replace(f":'{key}_password'", f"'{passwords[value]}'")
    await admin.execute(bootstrap)
    for key, role in (("app", "maxitor_core"), ("installer", "maxitor_installer"), ("ext_events", "ext_events")):
        db[key] = f"postgresql://{role}:{passwords[key]}@" + db["postgres"].split("@")[1]
    await _schema(db, previous=previous)
    await admin.execute(f"""
        CREATE ROLE ext_events LOGIN PASSWORD '{passwords["ext_events"]}';
        CREATE SCHEMA ext_events AUTHORIZATION maxitor_installer;
        ALTER ROLE ext_events SET search_path = ext_events;
        SET ROLE maxitor_installer;
        SET search_path = ext_events
    """)
    await admin.execute(files("maxitor.plugin_installer").joinpath("extensions/extension_migrations.sql").read_text())
    await admin.execute("""
        GRANT USAGE, CREATE ON SCHEMA ext_events TO ext_events;
        GRANT SELECT, INSERT ON extension_migrations TO ext_events;
        RESET ROLE;
        SET search_path = plugins, organization, platform, extensions, ext_events;
        ALTER ROLE postgres IN DATABASE postgres SET search_path = plugins, organization, platform, extensions, ext_events
    """)


async def _activate(conn, root):
    (wheel,) = (root / "wheels").glob("maxitor_extension_events-*.whl")
    await conn.execute(
        """INSERT INTO enabled_extensions VALUES
           ($1,'events','maxitor-extension-events',$2,$3,$4,$5,NULL)""",
        uuid4(),
        wheel.name.split("-")[1],
        hashlib.sha256(wheel.read_bytes()).hexdigest(),
        "a" * 32,
        BEGIN,
    )


async def upgrade_registry(root, db, conn):
    assert not await conn.fetchval("SELECT to_regclass('plugins.plugin_event_periods')")
    await _schema(db, upgrade=True)
    await _activate(conn, root)


async def _actors(conn, db):
    for who in ("admin", "member"):
        db[who] = str(uuid4())
        await conn.execute(
            """INSERT INTO account(id,name,email,policy_version,policy_accepted_at,policy_accepted_ip,created_at)
               VALUES($1,$2,$3,1,$4,'127.0.0.1',$4)""",
            db[who],
            who,
            f"{who}@example.test",
            BEGIN,
        )
    db["users"] = {}
    for org, code in ((ORG, "atlas"), (BIRCH, "birch")):
        await conn.execute(
            "INSERT INTO organization(id,name,code,created_by,created_at,who_may_invite) VALUES($1,$2,$3,$4,$5,'any_user')",
            org,
            code.title(),
            code,
            db["admin"],
            BEGIN,
        )
        for who in ("admin", "member"):
            user = str(uuid4())
            if who == "admin":
                db["users"][org] = user
            await conn.execute(
                """INSERT INTO "user"(organization_id,id,account_id,name,is_admin,status,created_at)
                   VALUES($1,$2,$3,$4,$5,'active',$6)""",
                org,
                user,
                db[who],
                who,
                who == "admin",
                BEGIN,
            )

    await conn.execute("""
        INSERT INTO user_versions(organization_id,id,valid_from_at,operation,account_id,name,is_admin,status,created_at)
        SELECT organization_id,id,created_at,'Fixture',account_id,name,is_admin,status,created_at FROM "user"
    """)


@asynccontextmanager
async def fresh_registry(root, state, name, *, previous=False):
    """Create a new temporary cluster per scenario. Do not consume connection settings from the shell."""
    with isolated(state, name) as (child, postgres):
        db = database(root, postgres)
        admin = await asyncpg.connect(db["postgres"])
        try:
            await _migrate(db, admin, previous=previous)
            if not previous:
                await _activate(admin, root)
            await _actors(admin, db)
            yield db, admin, child
        finally:
            await admin.close()
