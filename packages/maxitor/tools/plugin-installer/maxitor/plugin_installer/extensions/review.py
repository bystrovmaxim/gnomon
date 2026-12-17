# packages/maxitor/tools/plugin-installer/maxitor/plugin_installer/extensions/review.py
"""Decide the complete selection before creating a runtime or touching database objects."""

from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from maxitor.core.schemas import CoreSchemas
from maxitor.plugin_installer.extensions.profile import Pin, Profile, load, pinned
from maxitor.plugin_installer.extensions.settings import resolve
from maxitor_plugin_sdk.core_target import CoreTarget, core_from_bytes
from maxitor_plugin_sdk.extensions.catalog import decide_grants
from maxitor_plugin_sdk.extensions.lock import Entry, Lock
from maxitor_plugin_sdk.extensions.wheel import Wheel
from maxitor_plugin_sdk.extensions.wheel import review as review_wheel
from packaging.utils import canonicalize_name
from packaging.version import Version


@dataclass(frozen=True)
class Extension:
    """The checked input and its separate, private settings."""

    pin: Pin
    wheel: Wheel
    entry: Entry
    settings: dict[str, str] = field(repr=False)


@dataclass(frozen=True)
class Release:
    """The only package inputs that may satisfy the pinned core closure."""

    core: Pin
    digest: str
    dependencies: tuple[Pin, ...]
    extensions: tuple[Extension, ...]
    target: CoreTarget

    def lock(self, generation: str) -> Lock:
        """Project only non-secret fields into a new generation."""
        return Lock(
            generation, self.core.version, self.digest, self.core.sha256, tuple(ext.entry for ext in self.extensions)
        )


def _dependencies(profile: Profile) -> set[str]:
    pins = {pin.package: pin for pin in (profile.core, *profile.dependencies)}
    if len(pins) != 1 + len(profile.dependencies):
        raise ValueError("duplicate core dependency pin")
    pending = [("maxitor", "core"), ("maxitor", "")]
    visited: set[tuple[str, str]] = set()
    while pending:
        key = pending.pop()
        if key in visited:
            continue
        visited.add(key)
        name, extra = key
        for req in pins[name].requires:
            if req.marker and not req.marker.evaluate({"extra": extra}):
                continue
            target = canonicalize_name(req.name)
            if target not in pins:
                raise ValueError(f"core.manifest: missing {target} required by {name}")
            version = pins[target].version
            if not req.specifier.contains(version, prereleases=True):
                raise ValueError(f"{name} requires {target}{req.specifier}, pinned {version}")
            pending.extend((target, option) for option in {"", *req.extras})
    unused = pins.keys() - {name for name, _ in visited}
    if unused:
        raise ValueError(f"unrelated core pins: {', '.join(sorted(unused))}")
    return set(pins)


def _identity(
    items: tuple[dict[str, Any], ...], prior: tuple[Entry, ...], names: set[str], schemas: CoreSchemas
) -> None:
    ids = {item["id"]: item for item in items}
    missing = {entry.id for entry in prior} - ids.keys()
    if missing:
        raise ValueError(f"missing prepared or enabled extensions: {', '.join(sorted(missing))}")
    if len(ids) != len(items):
        raise ValueError("duplicate extension id")
    for identity, item in ids.items():
        if f"ext_{identity}" in vars(schemas).values() or identity in {"current", "releases"}:
            raise ValueError(f"{identity}: deployment path or schema collision")
        if item["package"] in names:
            raise ValueError(f"{identity}: package {item['package']} already belongs to another distribution")
        names.add(item["package"])
    for entry in prior:
        current = ids[entry.id]
        if entry.package != current["package"]:
            raise ValueError(f"{entry.id}: cannot replace {entry.package}")
        if entry.version == current["version"] and entry.sha256 != current["sha256"]:
            raise ValueError(f"{entry.id}: changed wheel sha256 for {entry.version}")


def _extension(root: Path, item: dict[str, Any]) -> Extension:
    pin = pinned(root, item)
    wheel = review_wheel(pin.data)
    if wheel.passport.id != item["id"] or wheel.name != pin.package:
        raise ValueError(f"{item['id']}: passport or distribution mismatch")
    approvals = {name: tuple(sorted(rights)) for name, rights in item["sockets"].items()}
    entry = Entry(item["id"], pin.package, pin.version, pin.wheel, pin.sha256, approvals)
    return Extension(pin, wheel, entry, resolve(root, wheel.passport, item["settings"]))


def review(
    path: Path, selected: Lock | None = None, enabled: Iterable[Entry] = (), schemas: CoreSchemas = CoreSchemas()
) -> Release:
    """An omission or a new right invalidates the entire release, including first setup."""
    profile = load(path)
    previous = selected.extensions if selected else ()
    _identity(profile.entries, (*previous, *enabled), _dependencies(profile), schemas)
    target = core_from_bytes(profile.core.data, Version(profile.core.version))
    extensions = tuple(_extension(path.parent, item) for item in sorted(profile.entries, key=lambda item: item["id"]))
    decide_grants(
        target, (item.wheel.passport for item in extensions), {item.entry.id: item.entry.sockets for item in extensions},
        source="profile",
    )
    return Release(profile.core, profile.digest, profile.dependencies, extensions, target)
