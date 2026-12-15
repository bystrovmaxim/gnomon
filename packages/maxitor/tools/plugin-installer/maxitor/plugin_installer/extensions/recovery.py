# packages/maxitor/tools/plugin-installer/maxitor/plugin_installer/extensions/recovery.py
"""Resolve the actual selection and recognize private credentials from a committed preparation."""

import json
import os
import re
import stat
from pathlib import Path
from uuid import uuid4

from maxitor.core.extensions.settings_file import flush_directory
from maxitor.plugin_installer.extensions.publication import durable_file
from maxitor_plugin_sdk.extensions.lock import Lock, read_lock


def _lock(root: Path, generation: str) -> Lock:
    if not re.fullmatch("[a-f0-9]{32}", generation):
        raise ValueError("invalid deployment generation")
    path = root / "releases" / generation / "extensions/extensions.lock"
    if path.resolve(strict=True) != path or not path.is_file():
        raise ValueError("unsafe deployment lock")
    lock = read_lock(path.read_bytes())
    if lock.generation != generation:
        raise ValueError("mismatched deployment generation")
    return lock


def selected(link: Path) -> Lock | None:
    """Absence differs from an unreadable selection, dangling link or foreign directory."""
    try:
        current = os.readlink(link)
    except FileNotFoundError:
        return None
    except OSError:
        raise ValueError("expected a deployment selection link") from None
    match = re.fullmatch("releases/([a-f0-9]{32})/extensions", current)
    if not match:
        raise ValueError("invalid deployment selection target")
    return _lock(link.parent, match[1])


def _record(generation: str, identity: str) -> dict[str, str]:
    return {"generation": generation, "role": f"ext_{identity}", "settings": f"extensions/{identity}/{identity}.env"}


def remember(candidate: Path, identities: set[str]) -> None:
    """Persist only locations before committing roles. A selected generation always wins over a record."""
    if not identities:
        return
    root = candidate.parent.parent / ".prepared"
    root.mkdir(mode=0o700, exist_ok=True)
    if root.is_symlink() or root.stat().st_uid != os.geteuid() or root.stat().st_mode & 0o077:
        raise ValueError("unsafe preparation directory")
    for identity in sorted(identities):
        path = root / f"{identity}.json"
        temporary = root / uuid4().hex
        durable_file(temporary, json.dumps(_record(candidate.name, identity)).encode(), 0o600)
        os.replace(temporary, path)
    flush_directory(root)
    flush_directory(root.parent)


def forget(link: Path, lock: Lock) -> None:
    """Remove superseded evidence only after confirming the new selection. Retain every generation."""
    directory = link.parent / ".prepared"
    if directory.is_symlink():
        raise OSError("unsafe recovery directory")
    if directory.is_dir():
        for entry in lock.extensions:
            (directory / f"{entry.id}.json").unlink(missing_ok=True)
        flush_directory(directory)


def recover(link: Path, identity: str, package: str) -> str:
    """An orphan login needs matching operator evidence and an independent core login check."""
    path = link.parent / ".prepared" / f"{identity}.json"
    try:
        if path.parent.stat().st_uid != os.geteuid() or path.parent.stat().st_mode & 0o077:
            raise ValueError
        info = path.lstat()
        if (
            path.resolve() != path
            or not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1
            or info.st_uid != os.geteuid()
            or stat.S_IMODE(info.st_mode) != 0o600
        ):
            raise ValueError
        record = json.loads(path.read_bytes())
        generation = str(record["generation"])
        if record != _record(generation, identity):
            raise ValueError
        lock = _lock(link.parent, generation)
        if not any(entry.id == identity and entry.package == package for entry in lock.extensions):
            raise ValueError
        return generation
    except (OSError, TypeError, KeyError, ValueError):
        raise ValueError(f"{identity}: no matching protected preparation record") from None
