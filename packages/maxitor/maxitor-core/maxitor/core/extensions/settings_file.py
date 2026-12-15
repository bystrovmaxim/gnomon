# packages/maxitor/maxitor-core/maxitor/core/extensions/settings_file.py
"""Core-owned extension settings. Never evaluate, interpolate or export a line."""

import json
import os
import re
import stat
from pathlib import Path

from maxitor_plugin_sdk.extensions.passport import DOCUMENT

PASSWORD = "MAXITOR_EXTENSION_DB_PASSWORD"
_RESERVED = frozenset(DOCUMENT["properties"]["settings"]["items"]["properties"]["name"]["not"]["enum"]) - {PASSWORD}


def _check(key: str, value: object) -> None:
    if key in _RESERVED or not re.fullmatch("[A-Z_][A-Z0-9_]*", key):
        raise ValueError("invalid or reserved private key")
    if not isinstance(value, str) or not value or "\0" in value:
        raise ValueError("expected a nonempty private value")


def flush_directory(path: Path) -> None:
    """Make a new directory entry durable before acknowledging it to setup."""
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _directory(path: Path) -> None:
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
        raise ValueError("expected a private core directory")


def read_settings(path: Path) -> dict[str, str]:
    """Open a regular file by descriptor and validate ownership before reading any bytes."""
    _directory(path.parent)
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        raise ValueError("missing or unsafe private settings") from None
    values: dict[str, str] = {}
    with os.fdopen(fd, "r", encoding="utf-8", newline="\n") as stream:
        info = os.fstat(fd)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1
            or info.st_uid != os.geteuid()
            or stat.S_IMODE(info.st_mode) != 0o600
        ):
            raise ValueError("expected a core-owned 0600 settings file")
        for line in stream:
            key, sep, raw = line.partition("=")
            if not sep or key in values or not raw.endswith("\n"):
                raise ValueError("invalid or duplicate private setting")
            try:
                value = json.loads(raw)
            except (ValueError, RecursionError):
                raise ValueError("invalid private setting encoding") from None
            _check(key, value)
            values[key] = value
    if PASSWORD not in values:
        raise ValueError("missing private login")
    return values


def write_settings(path: Path, values: dict[str, str]) -> None:
    """Create one new file. An interrupted operation cannot overwrite an existing credential."""
    _directory(path.parent)
    if PASSWORD not in values:
        raise ValueError("missing private login")
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            os.fchmod(fd, 0o600)
            for name, value in sorted(values.items()):
                _check(name, value)
                stream.write(f"{name}={json.dumps(value, ensure_ascii=False)}\n")
            stream.flush()
            os.fsync(fd)
        flush_directory(path.parent)
    except BaseException:
        path.unlink(missing_ok=True)
        raise
