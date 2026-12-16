# packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/core_target.py
"""Select one Maxitor distribution for offline plugin and extension checks."""

import json
from dataclasses import dataclass
from hashlib import sha256
from importlib import metadata
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

from packaging.version import InvalidVersion, Version

from maxitor_plugin_sdk.compat import CorePassport
from maxitor_plugin_sdk.events.catalog import MAX_CONTRACT_BYTES, member, read_json
from maxitor_plugin_sdk.events.evidence import MEMBER, validate_contract
from maxitor_plugin_sdk.events.projection import project
from maxitor_plugin_sdk.events.release import Release
from maxitor_plugin_sdk.extensions.files import MAX_YAML_BYTES, distribution, open_wheel, read_yaml

_ROOT = "maxitor/core"
_PASSPORT = "maxitor-core.yaml"
CATALOG = "extension-sockets.yaml"


@dataclass(frozen=True)
class CoreTarget:
    """The selected core carries event evidence independently of its optional private socket catalog."""

    passport: CorePassport
    catalog: bytes | None
    writer: Release | None = None


def _passport(raw: bytes, version: str) -> CorePassport:
    document = read_yaml(raw, _PASSPORT)
    if "version" in document:
        raise ValueError(f"maxitor {version}: unexpected version in {_PASSPORT}, expected format 2")
    return CorePassport.of({**document, "version": version})


def _local_wheel(path: Path, requested: Version) -> CoreTarget:
    try:
        data = path.read_bytes()
    except OSError:
        raise ValueError(f"cannot read core wheel {path.name}") from None
    return core_from_bytes(data, requested)


def core_from_bytes(data: bytes, requested: Version) -> CoreTarget:
    """Review the exact bytes held by setup, without reopening a mutable input path."""
    with open_wheel(data) as archive:
        name, version, _ = distribution(archive)
        if name != "maxitor":
            raise ValueError(f"expected maxitor, found {name}")
        if Version(version) != requested:
            raise ValueError(f"requested maxitor {requested}, found {version}")
        passport = _passport(member(archive, f"{_ROOT}/{_PASSPORT}", MAX_YAML_BYTES) or b"", version)
        contract = read_json(member(archive, f"{_ROOT}/{MEMBER}", MAX_CONTRACT_BYTES) or b"")
        writer = _writer(passport, contract, sha256(data).hexdigest())
        catalog = f"{_ROOT}/{CATALOG}"
        return CoreTarget(passport, archive.read(catalog) if catalog in archive.namelist() else None, writer)


def _writer(passport: CorePassport, contract: dict[str, Any], digest: str) -> Release:
    validate_contract(contract, "core", passport.version, passport.sends)
    return Release.of(contract, digest)


def _installed_root(build: metadata.Distribution) -> Path:
    """Resolve editable installs from this distribution's origin, never from the import path."""
    origin = json.loads(build.read_text("direct_url.json") or "{}")
    if origin.get("dir_info", {}).get("editable"):
        url = urlsplit(origin["url"])
        if url.scheme != "file":
            raise ValueError("expected a local editable maxitor distribution")
        return Path(unquote(url.path)) / "maxitor-core" / _ROOT
    return Path(str(build.locate_file(_ROOT)))


def _read(path: Path, limit: int = MAX_YAML_BYTES) -> bytes:
    try:
        with path.open("rb") as stream:
            return stream.read(limit + 1)
    except OSError:
        raise ValueError(f"cannot read installed {path.name}") from None


def select_core(version: str, core_wheel: Path | None = None) -> CoreTarget:
    """An explicit wheel always wins. LookupError asks the caller to supply a matching build."""
    try:
        requested = Version(version)
    except InvalidVersion:
        raise LookupError("invalid --core version") from None
    if core_wheel is not None:
        return _local_wheel(core_wheel, requested)
    try:
        installed = metadata.distribution("maxitor")
    except metadata.PackageNotFoundError:
        raise LookupError(f"maxitor {requested} is not installed, supply --core-wheel") from None
    if Version(installed.version) != requested:
        raise LookupError(f"requested maxitor {requested}, installed {installed.version}, supply --core-wheel")
    root = _installed_root(installed)
    passport = _passport(_read(root / _PASSPORT), installed.version)
    catalog = root / CATALOG
    if root.parents[1].name == "maxitor-core":
        graph = root.parents[2] / "maxitor-web" / "graph.json"
        contract = project(json.loads(_read(graph, 64 * 1024 * 1024)), installed.version)
    else:
        contract = read_json(_read(root / MEMBER, MAX_CONTRACT_BYTES))
    return CoreTarget(passport, _read(catalog) if catalog.is_file() else None, _writer(passport, contract, ""))
