"""OS accounts, process execution and database queries on the disposable extension host."""

import asyncio
import json
import subprocess
from pathlib import Path

import asyncpg

ROOT = Path("/stand")
LINK = ROOT / "deployment/current"
LOCK = LINK / "extensions.lock"
SECRET = LINK / "probe/probe.env"
CORE, INSTALLER, GROUP = 24001, 24002, 24000
BASE = {"PATH": "/usr/local/bin:/usr/bin:/bin"}


def credentials():
    return json.loads((ROOT / "credentials").read_bytes())


def dsn(user):
    role = "postgres" if user == "postgres" else f"maxitor_{user}"
    return f"postgresql://{role}:{credentials()[user]}@127.0.0.1:5432/maxitor"


def user(uid):
    return dict(user=uid, group=GROUP, extra_groups=[], cwd="/", start_new_session=True)


def clean(output):
    protected = [*credentials().values(), *(p.read_text() for p in (ROOT / "private").glob("*")), "SCRAM-SHA-256$"]
    for path in LINK.parent.glob("releases/*/extensions/probe/probe.env"):
        for line in path.read_text().splitlines():
            if line.startswith("MAXITOR_EXTENSION_DB_PASSWORD="):
                protected.append(json.loads(line.partition("=")[2]))
    if any(token and token in output for token in protected):
        raise AssertionError("Sensitive value in diagnostics")
    return output


def command(args, *, uid=INSTALLER, env=None, code=0, contains=(), data=None):
    result = subprocess.run(
        args, env=env or BASE, input=data or "", text=True, capture_output=True, timeout=300, **user(uid)
    )
    text = clean(result.stdout + result.stderr)
    assert result.returncode == code and all(word in text for word in contains), (
        args[0],
        result.returncode,
        contains,
        text[-1100:],
    )
    return text.strip()


async def sql(query, *args, database="maxitor", execute=False):
    db = await asyncpg.connect(dsn("postgres"), database=database)
    try:
        if execute:
            return await db.execute(query, *args)
        return [list(row) for row in await db.fetch(query, *args)]
    finally:
        await db.close()


def rows(query, *args):
    return asyncio.run(sql(query, *args))


def value(query, *args):
    return rows(query, *args)[0][0]


def change(query, *args, database="maxitor"):
    asyncio.run(sql(query, *args, database=database, execute=True))


def exists(table):
    return value("SELECT to_regclass($1) IS NOT NULL", table)


def observations():
    if not exists("ext_probe.observations"):
        return []
    return rows(
        "SELECT id::text, core_version, to_jsonb(o)->>'label' FROM ext_probe.observations o ORDER BY created_at, id"
    )


def ledger():
    if not exists("ext_probe.extension_migrations"):
        return []
    return rows("SELECT id::text, name, sha256, release_version FROM ext_probe.extension_migrations ORDER BY ordinal")


def inventory():
    return rows("SELECT extension_key, version, wheel_sha256, generation FROM platform.enabled_extensions ORDER BY 1")


def plugins():
    return rows(
        "SELECT organization_id::text, plugin_version_id::text, state, reason FROM plugins.organization_plugin ORDER BY 1,2"
    )
