# packages/maxitor/tools/plugin-installer/maxitor/plugin_installer/extensions/profile.py
"""Read a closed administrator profile and retain verified wheel bytes until installation."""

import hashlib
import os
import stat
import sys
from dataclasses import dataclass, field
from email.parser import BytesHeaderParser
from pathlib import Path
from typing import Any

from maxitor_plugin_sdk.extensions.files import check_path, distribution, open_wheel, read_yaml
from maxitor_plugin_sdk.extensions.lock import document, validate
from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet
from packaging.tags import sys_tags
from packaging.utils import parse_wheel_filename
from packaging.version import Version

_TAGS = frozenset(sys_tags())


@dataclass(frozen=True)
class Pin:
    """A local install input checked against both the manifest and embedded metadata."""

    package: str
    version: str
    wheel: str
    sha256: str
    requires: tuple[Requirement, ...]
    data: bytes = field(repr=False)


@dataclass(frozen=True)
class Profile:
    """Inputs before evaluating the operator's per-extension grants."""

    digest: str
    core: Pin
    dependencies: tuple[Pin, ...]
    entries: tuple[dict[str, Any], ...] = field(repr=False)


def local_file(root: Path, relative: str, *, private: bool = False) -> tuple[Path, bytes]:
    """Walk relative to directory descriptors so intermediate links cannot leave the supplied root."""
    check_path(relative)
    parts = relative.split("/")
    directory = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for part in parts[:-1]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=directory)
            os.close(directory)
            directory = child
        fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise ValueError("expected an unlinked regular input file")
            if private and (info.st_uid != os.geteuid() or info.st_mode & 0o077):
                raise ValueError("expected a private file owned by the operator")
            return root / relative, stream.read()
    except OSError:
        raise ValueError("missing or unsafe local file") from None
    finally:
        os.close(directory)


def _metadata(data: bytes, package: str, version: str) -> tuple[Requirement, ...]:
    with open_wheel(data) as archive:
        name, release, info = distribution(archive)
        if (name, release) != (package, version):
            raise ValueError(f"{package}=={version}: METADATA identifies {name}=={release}")
        headers = BytesHeaderParser().parsebytes(archive.read(f"{info}/METADATA"))
        if package == "maxitor" and "core" not in headers.get_all("Provides-Extra", []):
            raise ValueError("maxitor wheel does not advertise the core extra")
        if not SpecifierSet(headers.get("Requires-Python", "")).contains(".".join(map(str, sys.version_info[:3]))):
            raise ValueError(f"{package}: incompatible Python")
        try:
            requires = tuple(Requirement(value) for value in headers.get_all("Requires-Dist", []))
        except ValueError:
            raise ValueError(f"{package}: invalid Requires-Dist") from None
        if any(item.url for item in requires):
            raise ValueError(f"{package}: direct dependency URLs are unsupported")
        return requires


def pinned(root: Path, record: dict[str, Any]) -> Pin:
    """Read once. Subsequent package operations consume the retained bytes."""
    package, version = record["package"], record["version"]
    try:
        path, data = local_file(root, record["wheel"])
        name, release, _, tags = parse_wheel_filename(path.name)
        if name != package or release != Version(version) or not tags.intersection(_TAGS):
            raise ValueError
    except (OSError, ValueError):
        raise ValueError(f"{package}=={version}: expected a compatible local wheel") from None
    if hashlib.sha256(data).hexdigest() != record["sha256"]:
        raise ValueError(f"{package}: wheel sha256 mismatch")
    return Pin(package, version, path.name, record["sha256"], _metadata(data, package, version), data)


def load(path: Path) -> Profile:
    """The profile pins raw manifest bytes before parsing any package paths."""
    try:
        _, raw = local_file(path.parent, path.name)
    except (OSError, ValueError):
        raise ValueError("cannot read setup profile") from None
    profile = read_yaml(raw, "extension-profile")
    validate(profile, "extension-profile")
    core: Any = profile["core"]
    source, raw = local_file(path.parent, core["manifest"])
    if hashlib.sha256(raw).hexdigest() != core["sha256"]:
        raise ValueError("core.manifest sha256 mismatch")
    manifest = document(raw, "core-manifest")
    if manifest["core"]["package"] != "maxitor":
        raise ValueError("core.manifest must pin maxitor")
    entries: Any = profile["extensions"]
    return Profile(
        core["sha256"],
        pinned(source.parent, manifest["core"]),
        tuple(pinned(source.parent, item) for item in manifest["dependencies"]),
        tuple(entries),
    )
