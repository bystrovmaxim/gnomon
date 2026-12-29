"""Host side of an isolated installation. No user-supplied DSNs, names or ports."""

import json
import os
import re
import secrets
import socket
import stat
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

from tests.extension_host.build_probe import ROOT

HERE = Path(__file__).resolve().parent
LABEL = "maxitor.events.stand"
MARKER = ".events-stand.json"


def bind_fixtures(root, *, optional=False, references=False):
    """Load the packaged extension and pin both tenant ids before importing registry defaults."""
    if references:
        from . import reference_build

        reference_build.bind(root)
    if optional:
        # No optional package enters the import path. Admission verifies the files for each isolated actor.
        owner = owned(root)
        pinned = root / "optional" / "manifest.json"
        if pinned.is_symlink() or not pinned.is_file() or json.loads(pinned.read_bytes()).get("stand") != owner["id"]:
            raise ValueError("Missing or foreign optional release manifest")
    sys.path[:0] = [
        str(root / "package"),
        str(HERE),
        str(HERE / "fixtures"),
        str(ROOT / "packages/maxitor-extension-events/tests"),
    ]
    import events_host
    from plugin_database import ATLAS, BIRCH

    events_host.ORG, events_host.BIRCH = ATLAS, BIRCH


def docker(*args, data=None, env=None):
    result = subprocess.run(["docker", *map(str, args)], input=data, capture_output=True, env=env)
    if result.returncode:
        details = result.stderr.decode(errors="replace").splitlines()
        error = details[-1].partition(":")[0] if details else ""
        code = error if re.fullmatch(r"[\w.]+", error) else "unknown"
        locations = re.findall(r'File "(/harness/[^"]+)", line (\d+)', result.stderr.decode(errors="ignore"))
        raise RuntimeError(f"Docker {args[0]} failed ({result.returncode}, {code}, {locations[-3:]})")
    return result.stdout.decode().strip()


def local_only():
    if any(
        k in {"PGHOST", "PGHOSTADDR", "PGPORT", "PGDATABASE", "PGSERVICE", "PGSERVICEFILE", "PGUSER", "PGPASSWORD"}
        or k.endswith(("DATABASE_URL", "_DSN"))
        for k in os.environ
    ):
        raise ValueError("Remove database overrides before running the stand")
    endpoint = os.environ.get("DOCKER_HOST") or docker("context", "inspect", "--format", "{{.Endpoints.docker.Host}}")
    if not endpoint.startswith("unix:///") or ("DOCKER_CONTEXT" in os.environ and "DOCKER_HOST" in os.environ):
        raise ValueError("A local Docker engine is required")


def identity(root):
    info = root.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
        raise ValueError("Expected an owned directory")
    return dict(root=str(root.resolve()), device=info.st_dev, inode=info.st_ino)


def claim(root):
    record = identity(root)
    if any(root.iterdir()):
        raise ValueError("Expected a new empty directory")
    root.chmod(0o700)
    state = {**record, "id": secrets.token_hex(12)}
    with (root / MARKER).open("x") as stream:
        os.fchmod(stream.fileno(), 0o600)
        json.dump(state, stream)
    return state


def owned(root):
    expected = identity(root)
    path = root / MARKER
    if root.stat().st_mode & 0o077 or path.is_symlink() or not path.is_file():
        raise ValueError("Missing private stand marker")
    info = path.stat()
    if info.st_uid != os.getuid() or info.st_mode & 0o077 or info.st_nlink != 1:
        raise ValueError("Foreign stand marker")
    state = json.loads(path.read_bytes())
    if (
        not isinstance(state, dict)
        or any(state.get(k) != v for k, v in expected.items())
        or not re.fullmatch("[a-f0-9]{24}", str(state.get("id", "")))
    ):
        raise ValueError("Foreign stand directory")
    return state


def name(state, suffix):
    return f"events-{state['id']}-{suffix}"


def verify(state, suffix):
    target = name(state, suffix)
    kind, labels = ("volume", ".Labels") if suffix == "data" else ("container", ".Config.Labels")
    if docker(kind, "inspect", "-f", "{{index " + labels + ' "' + LABEL + '"}}', target) != state["id"]:
        raise ValueError("Refusing a foreign resource")
    return target


def cleanup(state):
    pending = []
    for suffix in ("app", "db", "data"):
        kind = "volume" if suffix == "data" else "container"
        key = name(state, suffix)
        actual = docker(
            kind,
            "ls",
            *(["-a"] if kind == "container" else []),
            "--format",
            "{{.Name}}" if kind == "volume" else "{{.Names}}",
            "--filter",
            "name=^" + key + "$",
        )
        if key in actual.splitlines():
            pending.append((suffix, verify(state, suffix)))
    for suffix, key in pending:
        verify(state, suffix)
        docker(*(["volume", "rm"] if suffix == "data" else ["rm", "-f", "-v"]), key)
    if (Path(state["root"]) / "removal/manifest.json").is_file() and re.fullmatch("[a-f0-9]{24}", state["id"]):
        images = docker("image", "ls", "--filter", "label=" + LABEL + "=" + state["id"], "--format", "{{.Repository}}:{{.Tag}}")
        for image in images.splitlines():
            if image.startswith("maxitor-removal-" + state["id"] + ":"):
                assert docker("image", "inspect", "-f", '{{index .Config.Labels "' + LABEL + '"}}', image) == state["id"]
                docker("image", "rm", image)


def secrets_for_run():
    return {
        key: secrets.token_urlsafe(36)
        for key in ("postgres", "core", "installer", "session", "web", "worker", "runner", "setup")
    }


def safe(text, credentials):
    if "postgresql://" in text or any(secret and secret in text for secret in credentials.values()):
        raise ValueError("Refusing sensitive diagnostics")
    return text


def launch(state, credentials, *, maxitor=False, track_commits=False, restartable=False):
    key = name(state, "db")
    port = ""
    if restartable:
        # Docker assigns a new random port on restart. Keep this one private endpoint for all clients.
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = str(sock.getsockname()[1])
    docker(
        "run",
        "-d",
        "--label",
        LABEL + "=" + state["id"],
        "--name",
        key,
        *([] if restartable else ["--tmpfs", "/var/lib/postgresql/data"]),
        "-p",
        f"127.0.0.1:{port}:5432",
        *(["-p", "127.0.0.1::8765", "-e", "POSTGRES_DB=maxitor"] if maxitor else []),
        "-e",
        "POSTGRES_PASSWORD",
        "postgres:16",
        *(["-c", "track_commit_timestamp=on"] if track_commits else []),
        env={**os.environ, "POSTGRES_PASSWORD": credentials["postgres"]},
    )
    verify(state, "db")
    for _ in range(150):
        if docker("exec", key, "sh", "-c", "pg_isready -h 127.0.0.1 -U postgres || true").endswith(
            "accepting connections"
        ):
            return key
        time.sleep(0.2)
    raise TimeoutError("Private PostgreSQL did not become ready")


def address(state, port):
    value = docker("port", verify(state, "db"), f"{port}/tcp")
    if not re.fullmatch(r"127\.0\.0\.1:[1-9][0-9]{0,4}", value):
        raise ValueError("Expected a private port")
    return value


@contextmanager
def isolated(state, group, *, track_commits=False):
    child = {**state, "id": state["id"] + "-" + group}
    try:
        password = secrets_for_run()
        launch(child, password, track_commits=track_commits, restartable=group.startswith("removal-recovery-"))
        yield child, "postgresql://postgres:" + password["postgres"] + "@" + address(child, 5432)
    finally:
        cleanup(child)


def agent(state, *args, background=False):
    return safe(
        docker(
            "exec",
            *(["-d"] if background else []),
            "-w",
            "/harness",
            verify(state, "app"),
            "python",
            "-u",
            "-m",
            "events_host.runtime",
            *args,
        ),
        {},
    )


def provision(root, state, image, *, upgrade=False):
    passwords = secrets_for_run()
    db = launch(state, passwords, maxitor=True)
    label = LABEL + "=" + state["id"]
    docker("volume", "create", "--label", label, name(state, "data"))
    volume = verify(state, "data")
    app = name(state, "app")
    docker(
        "run",
        "--init",
        "-d",
        "--name",
        app,
        "--network",
        "container:" + db,
        "--label",
        label,
        "-v",
        volume + ":/stand",
        image,
    )
    verify(state, "app")
    docker("exec", app, "mkdir", "-p", "/harness/events_host", "/harness/extension_host", "/stand/private")
    for item in ("extension_host", "test_extension_stand.py", "test_extension_admission.py"):
        if item == "extension_host":
            docker("cp", f"{HERE.parent / item}/.", f"{app}:/harness/{item}")
        else:
            docker("cp", HERE.parent / item, f"{app}:/harness/")
    for item in ("runtime.py", "supervisor.py", "review.py"):
        docker("cp", HERE / item, f"{app}:/harness/events_host/")
    prefix = f"\\set core_password {passwords['core']}\n\\set installer_password {passwords['installer']}\n"
    sql = (ROOT / "packages/maxitor/maxitor-core/maxitor/core/bootstrap.sql").read_bytes()
    docker(
        "exec",
        "-i",
        db,
        "psql",
        "-U",
        "postgres",
        "-d",
        "maxitor",
        "-v",
        "ON_ERROR_STOP=1",
        "-q",
        "-f",
        "-",
        data=prefix.encode() + sql,
    )
    docker("exec", "-i", app, "sh", "-c", "umask 077 && cat > /stand/credentials", data=json.dumps(passwords).encode())
    inputs = ("bundle", "wheels", "events.yaml", "empty.yaml", "baseline")
    for item in inputs:
        docker("cp", root / item, f"{app}:/stand/")
    # Docker preserves the host umask. Let the two fixture accounts read the public
    # release files even under umask 077, without touching credentials or private keys.
    paths = [f"/stand/{item}" for item in inputs]
    docker("exec", app, "chgrp", "-R", "24000", *paths)
    docker("exec", app, "chmod", "-R", "g+rX", *paths)
    print(agent(state, "upgrade" if upgrade else "init"), flush=True)
