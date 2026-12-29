"""Private browser fixtures for the owned, loopback-only removal stand. Never loaded by the shipped services."""

import asyncio
import importlib.util
import json
import os
import re
import secrets
import sys
import time
from contextlib import asynccontextmanager, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

STAND = "maxitor-removal-94"
HOME = Path.cwd() / ".core-stand"
PRIVATE = HOME / "events" / STAND / "private"
SEED = PRIVATE / "removal-browser.json"


def _owned():
    if (os.getenv("MAXITOR_STAND_CONTAINER") != STAND or os.getenv("MAXITOR_STAND_MAIL", "outbox") != "outbox"
            or PRIVATE.resolve(strict=True) != PRIVATE or PRIVATE.stat().st_uid != os.getuid()
            or PRIVATE.stat().st_mode & 0o077):
        raise ValueError("This journey requires the private removal stand and its own outbox")


def _helpers():
    spec = importlib.util.spec_from_file_location("seed", Path(__file__).with_name("reference_browser_setup.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


async def _members(email, codes):
    """Give the second fresh test account a current membership in just these disposable organizations."""
    import asyncpg

    db = await asyncpg.connect(os.environ["MAXITOR_CORE_DSN"])
    try:
        async with db.transaction():
            account = await db.fetchval("SELECT id FROM account WHERE email=$1", email)
            assert account
            for code in codes:
                org = await db.fetchval("SELECT id FROM organization WHERE code=$1", code)
                assert org
                await db.execute(
                    """WITH fresh AS (
                        INSERT INTO "user"(organization_id,id,account_id,name,is_admin,status,created_at)
                        VALUES($1,$2,$3,'Alex Morgan',true,'active',now()) RETURNING *)
                       INSERT INTO user_versions(organization_id,id,valid_from_at,operation,account_id,name,is_admin,status,created_at)
                       SELECT organization_id,id,created_at,'Fixture',account_id,name,is_admin,status,created_at FROM fresh""",
                    org, uuid4(), account,
                )
    finally:
        await db.close()


def prepare(port):
    """Register real accounts in the pinned runtime. Publish only bounded reference grants on stdout."""
    from maxitor.core.extensions.selection import Selection

    selection = Selection.pin(Path(os.environ["MAXITOR_EXTENSIONS_DIR"]))
    if not sys.flags.isolated:
        executable = str(selection.runtime / "bin/python")
        env = {key: value for key, value in os.environ.items() if not key.startswith(("PYTHON", "MAXITOR_INSTALLER_"))}
        env["VIRTUAL_ENV"] = str(selection.runtime)
        os.execve(executable, [executable, "-I", "-B", str(Path(__file__).resolve()), *sys.argv[1:]], env)
    selection.check_process()
    seed = _helpers()
    seed._local_database(STAND, int(port))
    origin, outbox = os.environ["MAXITOR_PUBLIC_URL"], HOME / "outbox"
    if not re.fullmatch(r"http://localhost:\d+", origin) or Path(os.environ["MAXITOR_MAIL_OUTBOX"]).resolve(strict=True) != outbox:
        raise ValueError("Expected the dedicated loopback browser stand")
    codes = {size: "rm-" + secrets.token_hex(7) for size in ("desktop", "phone", "beta")}
    tokens = []
    for display in ("Anna Morozova", "Alex Morgan"):
        email = "removal-" + secrets.token_hex(9) + "@example.com"
        with seed.TestClient(seed.create_app(), client=("127.0.0.1", 50000)) as client:
            seed._post(client, "sign-up", email=email, password=secrets.token_urlsafe(24) + "Aa9!")
            consent = seed._post(client, "sign-up/confirm", email=email, code=seed._confirmation(outbox, email))
            account = seed._post(client, "account", name=display, accepted=True, consent_token=consent["consent_token"])
            tokens.append(account["session_token"])
            if len(tokens) == 1:
                client.cookies.set(seed.SESSION_COOKIE, tokens[0])
                for size, code in codes.items():
                    result = seed._post(client, "organizations", code=code, name="Beta" if size == "beta" else "Alpha")
                    assert result["code"] == code
    asyncio.run(_members(email, codes.values()))
    grants = asyncio.run(seed._grants(list(codes.values())))
    with SEED.open("x") as output:
        os.fchmod(output.fileno(), 0o600)
        json.dump(dict(stand=STAND, origin=origin, codes=codes, token=tokens[0], secondToken=tokens[1]), output)
    return grants


def _control(action, size):
    if (size not in ("desktop", "phone") or SEED.is_symlink() or SEED.stat().st_uid != os.getuid()
            or SEED.stat().st_mode & 0o077 or json.loads(SEED.read_text())["stand"] != STAND):
        raise ValueError("Missing or invalid private seed")
    pause = PRIVATE / "pause"
    unknown = PRIVATE / "unknown"
    if action in ("pause-before-batch", "pause-after-first-batch"):
        if action == "pause-after-first-batch":
            (PRIVATE / "skip-pickup").touch(exist_ok=False)
        pause.touch(exist_ok=False)
    elif action == "unknown-count":
        unknown.touch(exist_ok=False)
    elif action == "resume-after-restart":
        unknown.unlink(missing_ok=True)
        if not pause.is_file():
            raise ValueError("Pause required before restart")
        signal = PRIVATE / "restart"
        signal.touch(exist_ok=False)
        start = time.monotonic()
        while signal.exists() or not (PRIVATE / "paused").exists():
            if time.monotonic() - start > 45:
                raise TimeoutError("The installer did not resume")
            time.sleep(0.1)
    elif action == "release-worker":
        unknown.unlink(missing_ok=True)
        pause.unlink(missing_ok=True)
        (PRIVATE / "skip-pickup").unlink(missing_ok=True)
    else:
        raise ValueError("Unknown stand control")
    print(json.dumps({"ok": True}))


async def installer():
    """Pause only between committed transactions in the real installer."""
    from maxitor.core.plugins.storage.plugin_registry_storage import PluginRegistryStorage
    from maxitor.plugin_installer import loop, process

    if not SEED.is_file() or SEED.is_symlink():
        raise ValueError("Missing private browser seed")
    claim = PluginRegistryStorage.claim_transaction
    count = PluginRegistryStorage.count_removal_rows

    @asynccontextmanager
    async def boundaries(store):
        async with claim(store):
            yield
        if not (PRIVATE / "pause").is_file():
            return
        if (PRIVATE / "skip-pickup").exists():
            (PRIVATE / "skip-pickup").unlink()
            return
        (PRIVATE / "paused").touch()
        try:
            async with asyncio.timeout(240):
                while (PRIVATE / "pause").exists():
                    if (PRIVATE / "restart").exists():
                        (PRIVATE / "paused").unlink(missing_ok=True)
                        (PRIVATE / "restart").unlink()
                        os.execv(sys.executable, [sys.executable, *sys.argv])
                    await asyncio.sleep(0.1)
        finally:
            (PRIVATE / "paused").unlink(missing_ok=True)

    async def counting(store, organization, tables):
        if (PRIVATE / "unknown").exists():
            raise ValueError("Simulated unavailable count")
        return await count(store, organization, tables)

    async def wait(seconds):
        await asyncio.sleep(min(seconds, 2))

    clock = SimpleNamespace(sleep=wait, TaskGroup=asyncio.TaskGroup, Queue=asyncio.Queue, timeout=asyncio.timeout)
    with (
        patch.object(loop, "asyncio", clock),
        patch.object(PluginRegistryStorage, "claim_transaction", boundaries),
        patch.object(PluginRegistryStorage, "count_removal_rows", counting),
    ):
        await process.run()


if __name__ == "__main__":
    _owned()
    if sys.argv[1] == "prepare":
        with redirect_stdout(sys.stderr):
            permissions = prepare(sys.argv[2])
        print(permissions)
    elif sys.argv[1] == "installer":
        asyncio.run(installer())
    else:
        _control(*sys.argv[1:])
