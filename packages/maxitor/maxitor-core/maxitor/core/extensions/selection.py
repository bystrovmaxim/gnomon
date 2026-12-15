# packages/maxitor/maxitor-core/maxitor/core/extensions/selection.py
"""Resolve one deployment generation. Retain the original link solely for coordination."""

import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

from maxitor_plugin_sdk.extensions.lock import Lock, read_lock


@dataclass(frozen=True, slots=True)
class Selection:
    """The resolved folder and interpreter never follow a later switch of the selection link."""

    link: Path
    generation: str

    @property
    def folder(self) -> Path:
        """Public lock and private per-extension payloads."""
        return self.link.parent / "releases" / self.generation / "extensions"

    @property
    def runtime(self) -> Path:
        """The virtual environment built at its permanent path."""
        return self.folder.parent / "runtime"

    @property
    def site(self) -> Path:
        """The selected interpreter's one local package tree."""
        return self.runtime / f"lib/python{sys.version_info.major}.{sys.version_info.minor}/site-packages"

    @classmethod
    def pin(cls, link: Path) -> "Selection":
        """Check the operator-owned layout before executing any selected package."""
        link = link.parent.resolve() / link.name
        try:
            target = os.readlink(link)
            match = re.fullmatch("releases/([a-f0-9]{32})/extensions", target)
            if not match:
                raise ValueError("deployment link must select releases/<generation>/extensions")
            selection = cls(link, match[1])
            selection._layout()
            selection.lock()
            return selection
        except OSError:
            raise ValueError("deployment link, runtime or extensions.lock is missing or unreadable") from None

    def _layout(self) -> None:
        root = self.link.parent
        owner = root.stat().st_uid
        for path in (
            root,
            root / "releases",
            self.folder.parent,
            self.folder,
            self.runtime,
            self.runtime / "bin",
            self.site,
        ):
            info = path.stat()
            if path.resolve(strict=True) != path or not path.is_dir() or info.st_uid != owner or info.st_mode & 0o022:
                raise ValueError(f"unsafe deployment directory {path.name}")
        interpreter = self.runtime / "bin/python"
        config = self.runtime / "pyvenv.cfg"
        if not interpreter.is_file() or not os.access(interpreter, os.X_OK) or config.is_symlink():
            raise ValueError("deployment requires a runnable isolated interpreter")
        flags = [
            line.partition("=")[2].strip().lower()
            for line in config.read_text(encoding="utf-8").splitlines()
            if line.partition("=")[0].strip().lower() == "include-system-site-packages"
        ]
        if flags != ["false"]:
            raise ValueError("deployment runtime must exclude system site-packages")

    def lock(self) -> Lock:
        """Read from the pinned location. A malformed lock never becomes an empty selection."""
        path = self.folder / "extensions.lock"
        try:
            info = path.lstat()
            if (
                path.is_symlink()
                or not path.is_file()
                or info.st_uid != self.folder.stat().st_uid
                or info.st_mode & 0o022
            ):
                raise ValueError
            lock = read_lock(path.read_bytes())
        except (ValueError, OSError):
            raise ValueError("deployment has an invalid extensions.lock") from None
        if lock.generation != self.generation:
            raise ValueError("deployment generation differs from extensions.lock")
        return lock

    def recheck(self) -> None:
        """Check the live selection only while holding the deployment guard."""
        try:
            if os.readlink(self.link) != f"releases/{self.generation}/extensions":
                raise ValueError("deployment changed while waiting for the guard")
            self._layout()
        except OSError:
            raise ValueError("deployment changed or disappeared during startup") from None

    def check_process(self) -> None:
        """Reject recursion, a borrowed site directory or a non-isolated server process."""
        if (
            not sys.flags.isolated
            or not sys.dont_write_bytecode
            or Path(sys.prefix) != self.runtime
            or Path(sys.executable) != self.runtime / "bin/python"
            or not Path(__file__).resolve().is_relative_to(self.site)
        ):
            raise ValueError("deployment must start with its selected isolated interpreter")


def generation_lock(root: Path, generation: str) -> Lock:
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
    return generation_lock(link.parent, match[1])
