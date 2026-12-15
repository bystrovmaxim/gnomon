"""Inside one disposable Linux host. Never use the developer's environment or a remote database."""

import asyncio
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import urlopen

import asyncpg
import yaml
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from maxitor_plugin_sdk.extensions.lock import read_lock
from test_extension_stand import check_digests, check_observations

from .build_probe import digest
from .contracts import VERSION

ROOT = Path("/stand")
LINK = ROOT / "deployment/current"
LOCK = LINK / "extensions.lock"
SECRET = LINK / "probe/probe.env"
PORT = 8765
PID = ROOT / "serving.json"
LOG = ROOT / "serve.log"
CORE, INSTALLER, GROUP = 24001, 24002, 24000
RULE = Path("/etc/sudoers.d/stand")
BASE = {"PATH": "/usr/local/bin:/usr/bin:/bin"}
KEY = "MAXITOR_PROBE_KEY"
LABEL = "MAXITOR_PROBE_LABEL"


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


def selected():
    return (os.readlink(LINK), LOCK.read_bytes()) if LINK.is_symlink() else None


def state():
    return selected(), inventory(), plugins(), observations(), ledger()


def profile(name):
    return yaml.safe_load((ROOT / name).read_bytes())


def write(name, data):
    (ROOT / name).write_text(yaml.safe_dump(data))
    return name


def inspector(mode, *args, data=None):
    return json.loads(
        command(
            [sys.executable, "-I", "-B", Path(__file__).with_name("inspect_probe.py"), mode, SECRET, *args],
            uid=CORE,
            data=data,
        )
    )


def settings(path):
    assert path.stat().st_uid == CORE and path.stat().st_mode & 0o777 == 0o600
    # A direct open as the installer must fail, even with the shared staging group.
    command(["test", "-r", path], code=1)
    command(["head", "-c", "0", path], code=1, contains=("Permission denied",))


def environment():
    return {
        **BASE,
        "MAXITOR_SESSION_SECRET": credentials()["session"],
        "MAXITOR_GATEWAY_KEY_FILE": str(ROOT / "key"),
        "MAXITOR_CORE_DSN": dsn("core"),
    }


def sudoers():
    endpoint = json.dumps({"host": "127.0.0.1", "port": 5432, "database": "maxitor"})
    args = f"{sys.executable} -I -m maxitor.core.extensions.prepare_settings {LINK} {CORE} {endpoint}"
    for char in (":", ","):
        args = args.replace(char, "\\" + char)
    RULE.write_text(f"installer ALL=(serving) NOPASSWD: {args}\n")
    RULE.chmod(0o440)
    subprocess.run(["visudo", "-cf", RULE], check=True, stdout=subprocess.DEVNULL)


def init():
    sudoers()
    LINK.parent.mkdir()
    os.chown(LINK.parent, INSTALLER, GROUP)
    for path in [ROOT / "private", *(ROOT / "private").iterdir()]:
        os.chown(path, INSTALLER, GROUP)
    key = ROOT / "key"
    key.write_bytes(
        Ed25519PrivateKey.generate().private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
        )
    )
    key.chmod(0o600)
    os.chown(key, CORE, GROUP)
    command(["maxitor-core", "migrate"], uid=CORE, env=environment())
    assert value("SHOW server_version_num").startswith("16")
    assert not inventory() and not LINK.exists()
    change("CREATE DATABASE pristine TEMPLATE maxitor", database="postgres")
    print("PostgreSQL 16 migrated, no activation, separate installer and serving accounts")


def installer_env():
    return {
        **BASE,
        "MAXITOR_INSTALLER_DSN": dsn("installer"),
        "MAXITOR_EXTENSIONS_DIR": str(LINK),
        "MAXITOR_CORE_USER": "serving",
        "MAXITOR_WHEEL_STORE": str(ROOT / "store"),
        "MAXITOR_PLUGIN_RUNTIME": str(ROOT / "runtime"),
    }


def setup(name, *, reason=None, fault=None, extra=None):
    before = state()
    previous = SECRET.resolve() if SECRET.is_file() else None
    args = ["maxitor", "setup", "--profile", ROOT / name]
    if fault:
        args = [sys.executable, "-m", "extension_host.faults", fault, ROOT / name]
    env = installer_env() | (extra or {})
    if fault:
        env["PYTHONPATH"] = "/harness"
    text = command(args, env=env, code=1 if reason else 0, contains=(reason,) if reason else ())
    if reason:
        assert before == state(), "rejected setup changed deployment or database"
        print("setup refused", name, text)
        return text
    assert before[1:] == state()[1:], "setup changed serving data"
    check_selection(name, previous, env)
    print("setup", name, text)
    return text


def check_selection(name, previous=None, env=None):
    requested = profile(name)
    core = requested["core"]
    manifest = ROOT / core["manifest"]
    pin = json.loads(manifest.read_bytes())["core"]
    lock = read_lock(LOCK.read_bytes())
    assert lock.generation == LINK.resolve().parent.name
    check_digests(lock, core, pin, digest(manifest), digest(manifest.parent / pin["wheel"]))
    (item,) = requested["extensions"]
    (entry,) = lock.extensions
    assert entry.version == item["version"] and entry.sha256 == item["sha256"] == digest(ROOT / item["wheel"])
    assert entry.sockets == {k: tuple(sorted(v)) for k, v in item["sockets"].items()}
    reference = item["settings"][KEY]
    key = (ROOT / reference["file"]).read_text() if "file" in reference else env[reference["env"]]
    settings(SECRET)
    if previous:
        settings(previous)
    assert inspector(
        "settings", *([previous] if previous else []), data=json.dumps({KEY: key, LABEL: item["settings"][LABEL]})
    )
    assert key not in clean(LOCK.read_text())
    for path in LINK.parent.glob(".prepared/*.json"):
        clean(path.read_text())
    (ROOT / "expected.json").write_text(json.dumps([digest(LOCK), item["settings"][LABEL]]))
    if not exists("ext_probe.observations"):
        assert exists("ext_probe.extension_migrations") and not ledger()
        assert value("SELECT rolcanlogin FROM pg_roles WHERE rolname='ext_probe'")
        print("ext_probe ready, empty ledger, observations absent, installer read denied")


def passport(port=PORT):
    with urlopen(f"http://127.0.0.1:{port}/api/v1/core/passport", timeout=1) as response:
        assert response.status == 200
        return json.load(response)


def observe():
    info = passport()
    assert info["version"] == VERSION
    if not LINK.exists():
        assert not inventory()
        print("Clean visit, GET /api/v1/core/passport", info["version"])
        return
    expected, label = json.loads((ROOT / "expected.json").read_text())
    assert expected == digest(LOCK)
    lock = read_lock(LOCK.read_bytes())
    (entry,) = lock.extensions
    assert inventory() == [["probe", entry.version, entry.sha256, lock.generation]]
    result = inspector("observe")
    assert result == observations() and result[-1][1] == info["version"]
    assert result[-1][2] == (None if entry.version == "1.0.0" else label)
    assert [r[1] for r in ledger()] == ["0001_observations.sql", "0002_label.sql"][
        : 1 if entry.version == "1.0.0" else 2
    ]
    print(
        "GET /api/v1/core/passport",
        json.dumps({"version": info["version"], "sdk": info["sdk"]}),
        "probe",
        entry.version,
        "observations",
        len(result),
        "first",
        result[0][0],
        "label",
        result[-1][2],
        "migrations",
        len(ledger()),
        "lock unchanged",
    )


def alive(pid):
    path = Path(f"/proc/{pid}/stat")
    if path.is_file():
        fields = path.read_text().split()
        if fields[2] != "Z":
            return fields[21]
    return None


def drain():
    if PID.exists():
        pid, started = json.loads(PID.read_text())
        if alive(pid) == started and started is not None:
            os.kill(pid, signal.SIGTERM)
            for _ in range(160):
                if alive(pid) != started:
                    break
                time.sleep(0.1)
            else:
                raise TimeoutError("Owned core did not drain")
        PID.unlink()
        clean(LOG.read_text())


def spawn(port, log):
    env = environment()
    if LINK.is_symlink():
        env["MAXITOR_EXTENSIONS_DIR"] = str(LINK)
    with log.open("w") as output:
        return subprocess.Popen(
            ["maxitor-core", "serve", "--host", "0.0.0.0", "--port", str(port)],
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=output,
            stderr=subprocess.STDOUT,
            **user(CORE),
        )


def ready(child, port, log, reason=None):
    for _ in range(300):
        if child.poll() is not None:
            break
        try:
            info = passport(port)
        except OSError:
            time.sleep(0.1)
        else:
            assert not reason, "a refused core answered a request"
            assert info["version"] == VERSION
            command(["grep", "-q", "MAXITOR_INSTALLER", f"/proc/{child.pid}/environ"], uid=CORE, code=1)
            return
    result = clean(log.read_text())
    assert reason and child.poll() and reason in result, (reason, result[-1400:])
    print("startup unready", reason)


def deployment_fingerprint():
    """Detect installer work at startup even if it leaves the same version selected."""
    roles = rows("SELECT oid, rolname, xmin::text FROM pg_authid ORDER BY oid")
    if not LINK.is_symlink():
        return roles, {}
    runtime = LINK.resolve().parent / "runtime"
    files = {p: p.stat().st_mtime_ns for p in runtime.rglob("*") if p.is_file()}
    return roles, files


def start(reason=None):
    assert not PID.exists(), "drain the previous server first"
    before = observations()
    old = ledger()
    runtime = deployment_fingerprint() if reason is None else None
    child = spawn(PORT, LOG)
    try:
        ready(child, PORT, LOG, reason)
        if reason:
            return
        assert runtime == deployment_fingerprint(), "serving changed a role or installed file"
        PID.write_text(json.dumps([child.pid, alive(child.pid)]))
        if LINK.exists():
            lock = read_lock(LOCK.read_bytes())
            expected, label = json.loads((ROOT / "expected.json").read_text())
            assert digest(LOCK) == expected
            check_observations(before, observations(), passport(), lock.extensions[0].version, label)
            assert ledger()[: len(old)] == old
        observe()
    except BaseException:
        if child.poll() is None:
            child.terminate()
            child.wait(timeout=20)
        PID.unlink(missing_ok=True)
        raise


def restart():
    drain()
    start()


def main():
    operation, *args = sys.argv[1:]
    if operation == "init":
        init()
    elif operation == "clean":
        start()
        drain()
    elif operation == "setup":
        setup(*args)
    elif operation in {"start", "restart", "observe", "drain"}:
        if operation in {"restart", "start"}:
            sudoers()
        if operation != "restart" or not LINK.exists():
            {"start": start, "observe": observe, "drain": drain, "restart": restart}[operation]()
        else:
            drain()
            bundle = ROOT / "bundle"
            hidden = ROOT / ".offline"
            bundle.rename(hidden)
            try:
                start()
            finally:
                hidden.rename(bundle)
    else:
        from importlib import import_module

        import_module(f"extension_host.{operation}").run()


if __name__ == "__main__":
    main()
