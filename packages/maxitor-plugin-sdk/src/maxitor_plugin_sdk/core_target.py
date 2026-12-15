# packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/core_target.py
"""Select one Maxitor distribution for offline plugin and extension checks."""

import json
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path
from urllib.parse import unquote, urlsplit

from packaging.version import InvalidVersion, Version

from maxitor_plugin_sdk.compat import FILE_KINDS, CorePassport
from maxitor_plugin_sdk.extensions.files import MAX_YAML_BYTES, distribution, open_wheel, read_yaml

_ROOT = "maxitor/core"
_PASSPORT = "maxitor-core.yaml"
CATALOG = "extension-sockets.yaml"


@dataclass(frozen=True)
class CoreTarget:
    """An older build can describe plugin compatibility without publishing a socket catalog."""

    passport: CorePassport
    catalog: bytes | None


def _positive(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _formats(values: object) -> bool:
    return (
        isinstance(values, list)
        and bool(values)
        and all(_positive(value) for value in values)
        and len(set(values)) == len(values)
    )


def _passport(raw: bytes, version: str) -> CorePassport:
    document = read_yaml(raw, _PASSPORT)
    if set(document) != {"id", "passport", "reads", "sdk"} or document["id"] != "maxitor":
        raise ValueError(f"{_PASSPORT}: expected the maxitor core passport")
    if not _positive(document["passport"]) or document["passport"] != 1 or not _positive(document["sdk"]):
        raise ValueError(f"{_PASSPORT}: expected format 1 and a positive SDK major")
    reads = document["reads"]
    if not isinstance(reads, dict) or set(reads) != set(FILE_KINDS) or not all(map(_formats, reads.values())):
        raise ValueError(f"{_PASSPORT}: invalid reads")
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
        try:
            passport = _passport(archive.read(f"{_ROOT}/{_PASSPORT}"), version)
        except KeyError:
            raise ValueError(f"missing {_PASSPORT}") from None
        catalog = f"{_ROOT}/{CATALOG}"
        return CoreTarget(passport, archive.read(catalog) if catalog in archive.namelist() else None)


def _installed_root(build: metadata.Distribution) -> Path:
    """Resolve editable installs from this distribution's origin, never from the import path."""
    origin = json.loads(build.read_text("direct_url.json") or "{}")
    if origin.get("dir_info", {}).get("editable"):
        url = urlsplit(origin["url"])
        if url.scheme != "file":
            raise ValueError("expected a local editable maxitor distribution")
        return Path(unquote(url.path)) / "maxitor-core" / _ROOT
    return Path(str(build.locate_file(_ROOT)))


def _read(path: Path) -> bytes:
    try:
        with path.open("rb") as stream:
            return stream.read(MAX_YAML_BYTES + 1)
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
    return CoreTarget(passport, _read(catalog) if catalog.is_file() else None)
