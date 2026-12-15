# packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/extensions/wheel.py
"""Bind the passport and its entry point to the fingerprint of the exact bytes reviewed."""

import configparser
import hashlib
import re
from dataclasses import dataclass
from zipfile import ZipFile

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
