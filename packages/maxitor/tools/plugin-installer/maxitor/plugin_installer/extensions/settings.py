# packages/maxitor/tools/plugin-installer/maxitor/plugin_installer/extensions/settings.py
"""Resolve private inputs and pass them to the trusted host operation on an anonymous pipe."""

import asyncio
import json
import os
import pwd
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import unquote, urlsplit

from maxitor.core.schemas import CoreSchemas
from maxitor.plugin_installer.extensions.profile import local_file
from maxitor_plugin_sdk.extensions.passport import Passport

if TYPE_CHECKING:
    from maxitor.plugin_installer.extensions.review import Extension


@dataclass(frozen=True)
class Host:
    """Trusted inputs supplied by the host outside the administrator's release profile."""

    link: Path
    dsn: str = field(repr=False)
    uid: int
    schemas: CoreSchemas = field(default_factory=CoreSchemas)


def resolve(root: Path, passport: Passport, fields: dict[str, Any]) -> dict[str, str]:
    """Resolve each secret exactly once per review without changing the host environment."""
    if passport.settings.keys() != fields.keys():
        raise ValueError(f"{passport.id}: missing or unknown setting")
    values = {}
    for name, secret in passport.settings.items():
        value = fields[name]
        if secret != isinstance(value, dict):
            raise ValueError(f"{passport.id}: {name} requires {'a private reference' if secret else 'plain text'}")
        if secret:
            try:
                value = (
                    os.environ[value["env"]]
                    if "env" in value
                    else local_file(root, value["file"], private=True)[1].decode("utf-8")
                )
            except (KeyError, OSError, ValueError):
                raise ValueError(f"{passport.id}: missing or unsafe private reference for {name}") from None
        if not isinstance(value, str) or not value or "\x00" in value:
            raise ValueError(f"{passport.id}: invalid or empty {name}")
        values[name] = value
    return values


def _destination(dsn: str) -> dict[str, str | int]:
    """Use only the host's fixed database endpoint. Never send URL credentials or options."""
    try:
        parts = urlsplit(dsn)
        port = parts.port or 5432
    except ValueError:
        raise ValueError("invalid setup database destination") from None
    if parts.scheme not in {"postgres", "postgresql"} or not parts.hostname or not parts.path.strip("/"):
        raise ValueError("setup requires an explicit PostgreSQL host and database")
    return {"host": parts.hostname, "port": port, "database": unquote(parts.path[1:])}


async def transfer(
    host: Host, candidate: Path, item: "Extension", baseline: str | None, source: str | None
) -> str | None:
    """The interpreter belongs to the installer host. The unpublished runtime never handles credentials."""
    command = [
        sys.executable,
        "-I",
        "-m",
        "maxitor.core.extensions.prepare_settings",
        str(host.link),
        str(host.uid),
        json.dumps(_destination(host.dsn)),
    ]
    options: dict[str, Any] = {}
    if host.uid != os.geteuid():
        if os.geteuid() == 0:
            options.update(user=host.uid, group=pwd.getpwuid(host.uid).pw_gid, extra_groups=[])
        else:
            command = ["/usr/bin/sudo", "-n", "-u", f"#{host.uid}", "--", *command]
    request = {
        "baseline": baseline,
        "candidate": candidate.name,
        "identity": item.entry.id,
        "source": source,
        "values": item.settings,
    }
    try:
        child = await asyncio.create_subprocess_exec(
            *command,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
            cwd="/",
            env={"PATH": os.defpath},
            **options,
        )
    except OSError:
        raise ValueError(f"{item.entry.id}: cannot launch core settings operation") from None
    try:
        response, _ = await asyncio.wait_for(child.communicate(json.dumps(request).encode()), timeout=45)
    except BaseException:
        if child.returncode is None:
            child.kill()
            await child.wait()
        raise
    if child.returncode == 0:
        if source is not None and response == b"ok":
            return None
        if source is None and response.startswith(b"SCRAM-SHA-256$"):
            return response.decode("ascii")
    raise ValueError(f"{item.entry.id}: private settings operation or login refused")
