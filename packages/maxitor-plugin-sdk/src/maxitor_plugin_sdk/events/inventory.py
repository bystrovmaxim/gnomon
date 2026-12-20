"""Read local catalogs of digest-pinned writer wheels without importing their code."""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator
from packaging.version import Version

from maxitor_plugin_sdk.checks import passport_problems
from maxitor_plugin_sdk.compat import PluginPassport, event_refusals
from maxitor_plugin_sdk.core_target import core_from_bytes
from maxitor_plugin_sdk.events.catalog import (
    MAX_CONTRACT_BYTES,
    PLUGIN,
    PluginWheel,
    read_json,
    review_wheel,
    verify_digest,
)
from maxitor_plugin_sdk.events.release import Release
from maxitor_plugin_sdk.extensions.files import open_wheel
from maxitor_plugin_sdk.extensions.passport import DOCUMENT
from maxitor_plugin_sdk.extensions.release import Release as ExtensionRelease
from maxitor_plugin_sdk.plugin_requirements import check_separate_plugins


@dataclass(frozen=True)
class Inventory:
    writers: tuple[Release, ...]
    plugins: tuple[PluginPassport, ...]
    active: tuple[ExtensionRelease, ...]
    selected: tuple[ExtensionRelease, ...] | None
    distributions: tuple[tuple[str, str], ...] = ()


def _read(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except OSError:
        raise ValueError(f"cannot read event catalog input {path.name}") from None


def _entry(root: Path, item: dict[str, str]) -> tuple[Release, PluginWheel | None]:
    if (
        not isinstance(item, dict)
        or set(item) != {"id", "version", "sha256", "wheel"}
        or not all(isinstance(v, str) and v for v in item.values())
    ):
        raise ValueError("event catalog requires id, version, sha256 and wheel")
    identity, version, digest = item["id"], item["version"], item["sha256"]
    raw = _read(root / item["wheel"])
    verify_digest(raw, digest)
    if identity in ("maxitor", "core"):
        target = core_from_bytes(raw, Version(version))
        if target.writer is None:
            raise ValueError(f"maxitor {version}: missing event contract")
        return target.writer, None
    with open_wheel(raw) as archive:
        passports = [n for n in archive.namelist() if n.count("/") == 1 and n.endswith("/" + PLUGIN)]
        if len(passports) != 1:
            raise ValueError(f"{identity} {version}: expected exactly one {PLUGIN}")
        wheel = review_wheel(archive, passports[0])
        passport = wheel.passport
        if passport_problems(passport) or (passport["id"], passport["version"], wheel.version) != (identity, version, version):
            raise ValueError(f"{identity} {version}: inconsistent plugin passport")
        contract = wheel.contract or {"producer": identity, "version": version, "events": {}, "capture": False}
        return Release.of(contract, digest, short_name=passport["name"]), wheel


def checked_writers(writers: Sequence[Release]) -> tuple[Release, ...]:
    """Compare adjacent versions, including an older release added after a newer one."""
    result: dict[tuple[str, Version], Release] = {}
    previous = None
    for item in sorted(writers, key=lambda w: (w.producer, Version(w.version))):
        key = item.producer, Version(item.version)
        if key in result:
            prior = result[key]
            if (
                prior.evidence != item.evidence
                or prior.short_name != item.short_name
                or (prior.digest and item.digest and prior.digest != item.digest)
            ):
                raise ValueError(f"{item.producer} {item.version}: conflicting evidence or wheel digest")
        elif previous is not None and previous.producer == item.producer:
            issues = event_refusals(previous.contract, item.contract)
            if issues:
                raise ValueError(issues[0].message)
        result[key] = item
        previous = item
    return tuple(result.values())


def read_catalogs(paths: Sequence[Path]) -> Inventory:
    writers = []
    wheels: list[PluginWheel] = []
    states: dict[str, dict[str, ExtensionRelease]] = {"active": {}}
    for path in paths:
        raw = _read(path)
        if len(raw) > MAX_CONTRACT_BYTES:
            raise ValueError("oversized event catalog")
        catalog = read_json(raw)
        if set(catalog) - {"releases", "active", "selected"} or not isinstance(catalog.get("releases", []), list):
            raise ValueError(f"{path.name}: invalid event catalog")
        for item in catalog.get("releases", []):
            release, wheel = _entry(path.parent, item)
            writers.append(release)
            if wheel is not None:
                wheels.append(wheel)
        for state in ("active", "selected"):
            if state in catalog:
                _merge(states.setdefault(state, {}), catalog[state])
    distributions = tuple(sorted({(w.passport["id"], w.dist) for w in wheels}))
    for wheel in wheels:
        if wheel.passport["passport"] in (6, 7):
            check_separate_plugins(wheel.packages, distributions)
    return Inventory(
        checked_writers(writers),
        tuple(PluginPassport.of(w.passport) for w in wheels),
        tuple(states["active"].values()),
        tuple(states["selected"].values()) if "selected" in states else None,
        distributions,
    )


def _merge(target: dict[str, ExtensionRelease], items: Any) -> None:
    if not isinstance(items, dict):
        raise ValueError("expected an extension version mapping")
    keys = Draft202012Validator(DOCUMENT["properties"]["id"])
    versions = Draft202012Validator(DOCUMENT["properties"]["version"])
    for name, version in items.items():
        if not keys.is_valid(name) or not versions.is_valid(version) or name in target:
            raise ValueError(f"{name}: invalid or duplicate extension version")
        Version(version)
        target[name] = ExtensionRelease(name, version)
