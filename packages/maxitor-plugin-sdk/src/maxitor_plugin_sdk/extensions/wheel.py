# packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/extensions/wheel.py
"""Bind the passport and its entry point to the fingerprint of the exact bytes reviewed."""

import configparser
import hashlib
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from zipfile import ZipFile

from packaging.utils import canonicalize_name

from maxitor_plugin_sdk.extensions.files import distribution, open_wheel
from maxitor_plugin_sdk.extensions.imports import check_sources
from maxitor_plugin_sdk.extensions.passport import FILENAME, Passport, read_passport

GROUP = "maxitor.extensions"
_HOST_COMMANDS = {
    "maxitor",
    "maxitor-core",
    "maxitor-plugin-installer",
    "maxitor-plugin-runner",
    "maxitor-plugin-check",
    "graph-builder",
    "repo-graph-port",
}
_DOTTED = r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*"


@dataclass(frozen=True)
class Wheel:
    """The public facts about a reviewed release. No settings values or loaded objects."""

    name: str
    sha256: str
    package: str
    passport: Passport


def _entry(archive: ZipFile, folder: str, identity: str) -> str:
    """Read the entry point as metadata. Resolving the callable belongs to startup."""
    parser = configparser.ConfigParser(interpolation=None, delimiters=("=",))
    parser.optionxform = str  # type: ignore[method-assign, assignment]  # Entry point names are case-sensitive.
    try:
        parser.read_string(archive.read(f"{folder}/entry_points.txt").decode("utf-8"))
        if parser.defaults() or list(parser[GROUP]) != [identity]:
            raise ValueError
        target = parser[GROUP][identity]
        if not re.fullmatch(f"{_DOTTED}:{_DOTTED}", target, re.ASCII):
            raise ValueError
    except (configparser.Error, KeyError, ValueError):
        raise ValueError(f"expected one {GROUP} entry named {identity} with a module and callable") from None
    for group in ("console_scripts", "gui_scripts"):
        if group in parser and _HOST_COMMANDS.intersection(key.casefold() for key in parser[group]):
            raise ValueError(f"{GROUP}: {group} shadows a host command")
    module = target.split(":")[0].replace(".", "/")
    if not any(path in archive.namelist() for path in (module + ".py", module + "/__init__.py")):
        raise ValueError(f"{GROUP} entry for {identity} names a missing module")
    return module


def _migrations(archive: ZipFile, package: str, directory: str) -> None:
    prefix = f"{package}/{directory}/"
    files = [p for p in archive.namelist() if p.startswith(prefix) and p.endswith(".sql")]
    if not files:
        raise ValueError(f"{FILENAME}: no SQL migrations in {prefix}")
    for path in files:
        try:
            sql = archive.read(path).decode("utf-8")
        except UnicodeDecodeError:
            raise ValueError(f"invalid UTF-8 migration {path}") from None
        if not sql.strip() or "\0" in sql or "/" in path[len(prefix) :]:
            raise ValueError(f"invalid SQL migration file {path}")


def review(data: bytes) -> Wheel:
    """Inspect all importable sources, including files unreachable from the declared entry."""
    with open_wheel(data) as archive:
        name, version, folder = distribution(archive)
        if name in {"maxitor", "maxitor-plugin-sdk", "aoa-action-machine", "aoa-fastapi-adapter"}:
            raise ValueError(f"extension would replace host distribution {name}")
        paths = [p for p in archive.namelist() if p.split("/")[-1] == FILENAME]
        if len(paths) != 1 or "/" not in paths[0]:
            raise ValueError(f"expected one package with {FILENAME}")
        package = paths[0].rsplit("/", 1)[0]
        passport = read_passport(archive.read(paths[0]))
        if passport.version != version:
            raise ValueError(f"{FILENAME} version {passport.version} differs from METADATA version {version}")
        module = _entry(archive, folder, passport.id)
        if module != package and not module.startswith(package + "/"):
            raise ValueError(f"{GROUP} entry does not belong to the package containing {FILENAME}")
        _migrations(archive, package, passport.migrations)
        check_sources(archive)
    return Wheel(name, hashlib.sha256(data).hexdigest(), package.replace("/", "."), passport)


def _installed_path(site: Path, member: str, info: str) -> Path | None:
    if member.endswith("/") or member == f"{info}/RECORD":
        return None
    data = info.removesuffix(".dist-info") + ".data/"
    if member.startswith(data):
        scheme, _, member = member[len(data):].partition("/")
        runtime = site.parents[2]
        if scheme == "data":
            return runtime / member
        if scheme == "scripts":
            return runtime / "bin" / member
        if scheme == "headers":
            return runtime / "include/site" / site.parent.name / info.rsplit("-", 2)[0] / member
        if scheme not in {"purelib", "platlib"}:
            raise ValueError("unsupported wheel installation scheme")
    return site / member


def _compare(site: Path, path: Path, expected: bytes) -> bool:
    if path.resolve() != path or not path.is_file():
        return False
    # PEP 427 scripts with a placeholder shebang are rewritten for the candidate interpreter.
    if path.parent == site.parents[2] / "bin" and expected.startswith((b"#!python\n", b"#!pythonw\n")):
        expected = b"#!" + os.fsencode(path.parent / "python") + b"\n" + expected.partition(b"\n")[2]
    return path.read_bytes() == expected


def verify_installed(site: Path, data: bytes, *, package: str | None = None) -> None:
    """Check local provenance and actual importable files without importing the installed project."""
    with open_wheel(data) as archive:
        name, _, info = distribution(archive)
        matches = [p for p in site.glob("*.dist-info") if canonicalize_name(p.name.removesuffix(".dist-info").rsplit("-", 1)[0]) == name]
        if matches != [site / info]:
            raise ValueError(f"{name}: missing or ambiguous installed distribution")
        try:
            origin = json.loads((site / info / "direct_url.json").read_bytes())
            digest = origin["archive_info"]["hashes"]["sha256"]
            if not origin["url"].startswith("file:") or digest != hashlib.sha256(data).hexdigest():
                raise ValueError
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            raise ValueError(f"{name}: installed wheel origin mismatch") from None
        owned = set()
        for member in archive.namelist():
            path = _installed_path(site, member, info)
            if path is None:
                continue
            if not _compare(site, path, archive.read(member)):
                raise ValueError(f"{name}: installed payload mismatch in {member}")
            owned.add(path)
        if package is not None:
            folder = site.joinpath(*package.split("."))
            for path in folder.rglob("*"):
                if path.is_symlink() or (path.is_file() and path not in owned and "__pycache__" not in path.parts):
                    raise ValueError(f"{name}: unexpected installed payload")
