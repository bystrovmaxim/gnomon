# packages/maxitor/tools/plugin-installer/maxitor/plugin_installer/extensions/publication.py
"""Durable immutable generations and one atomic selection point."""

import os
import pwd
import shutil
import stat
from pathlib import Path
from uuid import uuid4

from maxitor.core.extensions.settings_file import flush_directory
from maxitor.plugin_installer.extensions.review import Release
from maxitor_plugin_sdk.extensions.files import open_wheel
from maxitor_plugin_sdk.extensions.lock import Lock
from maxitor_plugin_sdk.extensions.passport import FILENAME


def allocate(link: Path) -> Path:
    """A venv contains absolute paths. Never move it after construction."""
    if link.name in {"", "releases", ".prepared"}:
        raise ValueError("invalid deployment selection path")
    root = link.parent
    root.mkdir(parents=True, exist_ok=True)
    if root.resolve() != root or root.stat().st_mode & 0o022 or root.stat().st_uid != os.geteuid():
        raise ValueError("setup requires a trusted operator-owned deployment parent")
    releases = root / "releases"
    releases.mkdir(exist_ok=True)
    if releases.is_symlink() or releases.stat().st_mode & 0o022 or releases.stat().st_uid != os.geteuid():
        raise ValueError("unsafe releases directory")
    candidate = releases / uuid4().hex
    candidate.mkdir()
    (candidate / "extensions").mkdir()
    return candidate


def durable_file(path: Path, data: bytes, mode: int = 0o644) -> None:
    """Acknowledge a file only after durable contents and a durable directory entry."""
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, mode)
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(fd)
    flush_directory(path.parent)


def payload(candidate: Path, release: Release, uid: int) -> None:
    """Hand the core account just the directory of this extension in the unpublished generation."""
    separate = uid != os.geteuid() and os.geteuid() != 0
    parent = candidate / "extensions"
    inputs = parent
    if separate:
        # The two service accounts share a dedicated group. Only the core operation creates private directories.
        inputs = candidate / ".incoming"
        inputs.mkdir()
        os.chown(parent, -1, pwd.getpwuid(uid).pw_gid)
        parent.chmod(0o1730)
    for item in release.extensions:
        directory = inputs / item.entry.id
        directory.mkdir(mode=0o755 if separate else 0o700)
        with open_wheel(item.pin.data) as archive:
            path = item.wheel.package.replace(".", "/") + "/" + FILENAME
            passport = archive.read(path)
        try:
            durable_file(directory / FILENAME, passport)
            durable_file(directory / item.pin.wheel, item.pin.data)
        except OSError:
            raise ValueError(f"{item.entry.id}: cannot write prepared payload") from None
        if uid != os.geteuid() and not separate:
            os.chown(directory, uid, -1, follow_symlinks=False)
    flush_directory(candidate / "extensions")


def finish_transfer(candidate: Path) -> None:
    """Remove temporary group write permission even if the private operation was interrupted."""
    incoming = candidate / ".incoming"
    if incoming.exists():
        (candidate / "extensions").chmod(0o755)
        shutil.rmtree(incoming)


def _flush_runtime(path: Path) -> None:
    def failed(error: OSError) -> None:
        raise error

    for root, _, files in os.walk(path, topdown=False, onerror=failed):
        for name in files:
            target = Path(root) / name
            if stat.S_ISREG(target.lstat().st_mode):
                with target.open("rb") as stream:
                    os.fsync(stream.fileno())
        flush_directory(Path(root))


def seal(candidate: Path, lock: Lock) -> None:
    """All settings have been acknowledged by the core user before this boundary."""
    if candidate.name != lock.generation:
        raise ValueError("candidate generation mismatch")
    if (candidate / "runtime").exists():
        _flush_runtime(candidate / "runtime")
    durable_file(candidate / "extensions/extensions.lock", lock.encode())
    for path in (candidate, candidate.parent, candidate.parent.parent):
        flush_directory(path)


def switch(link: Path, candidate: Path) -> None:
    """The sibling rename is the commit point. Pinned processes retain their original path."""
    pending = link.with_name(f".select-{candidate.name}")
    pending.symlink_to(f"releases/{candidate.name}/extensions", target_is_directory=True)
    try:
        os.replace(pending, link)
        flush_directory(link.parent)
    finally:
        pending.unlink(missing_ok=True)
