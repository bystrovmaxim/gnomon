# packages/maxitor/maxitor-core/maxitor/core/extensions/prepare_settings.py
"""Single-use host operation invoked as the core OS user over private stdin and stdout."""

import asyncio
import json
import os
import re
import secrets
import shutil
import sys
from pathlib import Path
from typing import Any

import asyncpg
from maxitor.core.extensions.settings_file import PASSWORD, flush_directory, read_settings, write_settings
from maxitor.core.plugins.scram import scram_verifier
from maxitor_plugin_sdk.extensions.lock import read_lock
from maxitor_plugin_sdk.extensions.passport import FILENAME, read_passport


def _folder(link: Path, generation: str, identity: str) -> Path:
    if not re.fullmatch("[0-9a-f]{32}", generation) or not re.fullmatch("[a-z][a-z0-9_]{0,58}", identity):
        raise ValueError("invalid private settings identity")
    folder = link.parent / "releases" / generation / "extensions" / identity
    if folder.resolve(strict=True) != folder or (folder / FILENAME).is_symlink():
        raise ValueError("unsafe private directory")
    if read_passport((folder / FILENAME).read_bytes()).id != identity:
        raise ValueError("private passport mismatch")
    return folder


async def _login(destination: dict[str, Any], identity: str, password: str) -> None:
    role = f"ext_{identity}"
    connection = await asyncpg.connect(**destination, user=role, password=password, timeout=10, command_timeout=10)
    try:
        if await connection.fetchval("SELECT current_user") != role:
            raise ValueError("wrong database identity")
    finally:
        await connection.close()


def _previous(link: Path, destination: dict[str, Any], request: dict[str, Any]) -> str:
    identity = request["identity"]
    source = request["source"]
    folder = _folder(link, source, identity)
    lock_path = folder.parent / "extensions.lock"
    if lock_path.is_symlink():
        raise ValueError("invalid settings source")
    lock = read_lock(lock_path.read_bytes())
    if lock.generation != source or identity not in {entry.id for entry in lock.extensions}:
        raise ValueError("stale settings source")
    previous = read_settings(folder / f"{identity}.env")
    if previous.keys() != {PASSWORD, *read_passport((folder / FILENAME).read_bytes()).settings}:
        raise ValueError("prior private settings do not match their passport")
    password = previous[PASSWORD]
    asyncio.run(_login(destination, identity, password))
    return password


def _receive(link: Path, generation: str, identity: str) -> None:
    """Create the private directory as an unprivileged core user on a two-account host."""
    if not re.fullmatch("[0-9a-f]{32}", generation) or not re.fullmatch("[a-z][a-z0-9_]{0,58}", identity):
        raise ValueError("invalid private settings identity")
    root = link.parent / "releases" / generation
    source = root / ".incoming" / identity
    if not source.exists():
        return
    parent = root / "extensions"
    if source.resolve() != source or parent.resolve() != parent or (parent / "extensions.lock").exists():
        raise ValueError("unsafe private staging path")
    target = parent / identity
    target.mkdir(mode=0o700)
    (wheel,) = source.glob("*.whl")
    for path in (source / FILENAME, wheel):
        if path.is_symlink() or not path.is_file():
            raise ValueError("unsafe private payload")
        with path.open("rb") as reader, (target / path.name).open("xb") as writer:
            shutil.copyfileobj(reader, writer)
            writer.flush()
            os.fsync(writer.fileno())
    flush_directory(target)
    # Setup owns the parent and syncs it when sealing the lock.


def prepare(link: Path, uid: int, destination: dict[str, Any], request: dict[str, Any]) -> str:
    """The installer establishes provenance for recovered sources before requesting the login check."""
    if uid != os.geteuid():
        raise ValueError("wrong effective core account")
    baseline = request["baseline"]
    target = os.readlink(link) if link.is_symlink() else None
    if (target != (f"releases/{baseline}/extensions" if baseline else None)) or (not target and link.exists()):
        raise ValueError("stale selection")
    identity, candidate, source = request["identity"], request["candidate"], request["source"]
    if baseline:
        lock = read_lock((link / "extensions.lock").read_bytes())
        if lock.generation != baseline or (identity in {entry.id for entry in lock.extensions} and source != baseline):
            raise ValueError("stale selection identity")
    if candidate in (baseline, source):
        raise ValueError("expected a fresh generation")
    _receive(link, candidate, identity)
    folder = _folder(link, candidate, identity)
    if (folder.parent / "extensions.lock").exists():
        raise ValueError("expected an unpublished candidate")
    values = request["values"]
    if values.keys() != read_passport((folder / FILENAME).read_bytes()).settings.keys() or PASSWORD in values:
        raise ValueError("invalid private settings")
    password = secrets.token_urlsafe(36) if source is None else _previous(link, destination, request)
    write_settings(folder / f"{identity}.env", {**values, PASSWORD: password})
    return scram_verifier(password) if source is None else "ok"


def main() -> int:
    """No error path prints payloads, database addresses or credentials."""
    try:
        link, uid, endpoint = sys.argv[1:]
        reply = prepare(Path(link), int(uid), json.loads(endpoint), json.load(sys.stdin.buffer))
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, asyncpg.PostgresError):
        return 1
    sys.stdout.write(reply)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
