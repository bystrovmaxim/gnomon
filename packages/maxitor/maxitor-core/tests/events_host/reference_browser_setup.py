"""Create fresh, narrowly scoped browser operators on the disposable local references stand."""

import asyncio
import json
import os
import re
import secrets
import subprocess
import sys
from contextlib import redirect_stdout
from email import message_from_bytes
from pathlib import Path
from urllib.parse import urlsplit

import asyncpg
from fastapi.testclient import TestClient
from maxitor.core.extensions.selection import Selection
from maxitor.core.server import create_app
from maxitor.core.tokens import SESSION_COOKIE


def _post(client, path, **data):
    response = client.post("/api/v1/" + path, json=data)
    if response.status_code != 200:
        raise RuntimeError(f"References browser setup refused {path} ({response.status_code})")
    return response.json()


def _confirmation(outbox, email):
    for path in outbox.glob("*.eml"):
        if path.is_symlink():
            continue
        letter = message_from_bytes(path.read_bytes())
        if letter["To"] == email:
            match = re.match(r"^(\d{3}) (\d{3})", str(letter["Subject"]))
            if match:
                return "".join(match.groups())
    raise RuntimeError("The local operator confirmation was not written to the stand outbox")


def _register(outbox, codes):
    email = "reference-" + secrets.token_hex(8) + "@example.com"
    with TestClient(create_app(), client=("127.0.0.1", 50000)) as client:
        _post(client, "sign-up", email=email, password=secrets.token_urlsafe(24) + "Aa9!")
        consent = _post(client, "sign-up/confirm", email=email, code=_confirmation(outbox, email))
        result = _post(client, "account", name="Anna Morozova", accepted=True, consent_token=consent["consent_token"])
        client.cookies.set(SESSION_COOKIE, result["session_token"])
        for code in codes:
            if _post(client, "organizations", code=code, name="Atlas")["code"] != code:
                raise ValueError("Unexpected organization code")
        return result["session_token"]


async def _grants(codes):
    database = await asyncpg.connect(os.environ["MAXITOR_CORE_DSN"])
    try:
        rows = await database.fetch("SELECT id, created_by FROM organization.organization WHERE code=ANY($1::text[])", codes)
        if len(rows) != len(codes) or len({row["created_by"] for row in rows}) != 1:
            raise ValueError("Missing isolated browser memberships")
        return ",".join(f"{row['id']}/{row['created_by']}/{action}" for row in rows for action in ("inspect", "retry", "repair"))
    finally:
        await database.close()


def _local_database(container, port):
    host = os.getenv("DOCKER_HOST") or subprocess.check_output(
        ["docker", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}"], text=True
    ).strip()
    if not host.startswith("unix:///") or (os.getenv("DOCKER_HOST") and os.getenv("DOCKER_CONTEXT")):
        raise ValueError("Expected a local Docker engine")
    binding = subprocess.check_output(["docker", "port", container, "5432/tcp"], text=True).strip()
    dsn = urlsplit(os.environ["MAXITOR_CORE_DSN"])
    if (dsn.scheme, dsn.hostname, dsn.port, dsn.username, dsn.path, dsn.query, binding) != (
        "postgresql", "127.0.0.1", port, "maxitor_core", "/maxitor", "", f"127.0.0.1:{port}"
    ):
        raise ValueError("The browser operator needs its own loopback database")


def prepare(container, port):
    """Create only the two journey organizations. Keep tokens off stdout and out of shared profiles."""
    if not re.fullmatch(r"maxitor-references-[a-z0-9][a-z0-9-]*", container):
        raise ValueError("Expected a dedicated references stand")
    _local_database(container, int(port))
    origin = os.environ["MAXITOR_PUBLIC_URL"]
    root = Path.cwd() / ".core-stand"
    outbox = root / "outbox"
    private = root / "events" / container / "private"
    if (
        not re.fullmatch(r"http://localhost:\d+", origin)
        or Path(os.environ["MAXITOR_MAIL_OUTBOX"]).resolve(strict=True) != outbox
        or private.resolve(strict=True) != private
        or private.stat().st_uid != os.getuid()
        or outbox.resolve(strict=True) != outbox
    ):
        raise ValueError("Expected the isolated stand's own outbox, URL and private directory")
    codes = {name: "ref-" + secrets.token_hex(7) for name in ("desktop", "phone")}
    token = _register(outbox, codes.values())
    grants = asyncio.run(_grants(list(codes.values())))
    path = private / "reference-browser.json"
    with path.open("x") as output:
        os.fchmod(output.fileno(), 0o600)
        json.dump(dict(stand=container, origin=origin, codes=codes, token=token), output)
    return grants


if __name__ == "__main__":
    # TestClient runs the real extension lifespan. Start it in the stand's pinned runtime like maxitor-core serve.
    selection = Selection.pin(Path(os.environ["MAXITOR_EXTENSIONS_DIR"]))
    if not sys.flags.isolated:
        executable = str(selection.runtime / "bin/python")
        env = {key: value for key, value in os.environ.items() if not key.startswith(("PYTHON", "MAXITOR_INSTALLER_"))}
        env["VIRTUAL_ENV"] = str(selection.runtime)
        os.execve(executable, [executable, "-I", "-B", str(Path(__file__).resolve()), *sys.argv[1:]], env)
    selection.check_process()
    with redirect_stdout(sys.stderr):
        permissions = prepare(*sys.argv[1:])
    print(permissions)
