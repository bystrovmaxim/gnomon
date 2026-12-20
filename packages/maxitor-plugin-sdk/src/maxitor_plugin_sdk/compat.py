# packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/compat.py
"""
The one place that decides whether plugins fit a core and each other.

::

    decide(core, plugins)                       a set as it would stand
    decide_change(core, installed, change)      the set after installing, upgrading or removing one plugin

Each answer is a list of refusals, empty when everything fits. A refusal names its kind and every side of the
conflict, so the person reading it knows what to change. Everything here is a pure function over passports.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from jsonschema import Draft202012Validator
from packaging.specifiers import InvalidSpecifier, SpecifierSet
from packaging.version import InvalidVersion, Version

from maxitor_plugin_sdk.checks import find_cycle
from maxitor_plugin_sdk.events.contract_changes import contract_changes
from maxitor_plugin_sdk.extensions.release import Release as ExtensionRelease
from maxitor_plugin_sdk.extensions.requirement import Requirement as ExtensionRequirement
from maxitor_plugin_sdk.references import ReferenceDeclarations, reference_declarations, reference_status

#: The names of the plugin files a core may read, as the core passport lists them.
FILE_KINDS = ("plugin-passport", "plugin-schema", "navigation", "foreign-keys")

Kind = Literal[
    "format", "core_range", "two_versions", "cycle", "sdk_major", "dependency", "event_contract", "extension_missing", "extension_range"
]


@dataclass(frozen=True)
class CorePassport:
    """What a core says of itself: its version, the formats it reads, the SDK major it is built with."""

    version: str
    reads: Mapping[str, Sequence[int]]
    sdk: int
    plugin_sdk_majors: tuple[int, ...] = ()
    sends: tuple[Mapping[str, Any], ...] = ()

    @classmethod
    def of(cls, document: Mapping[str, Any]) -> CorePassport:
        """From the answer of the core's CorePassportAction, or its file with a version."""
        data = dict(document)
        version = data.pop("version", None)
        if not isinstance(version, str):
            raise ValueError("maxitor-core.yaml: missing version")
        Version(version)
        label = f"maxitor {version} maxitor-core.yaml"
        if data.get("passport") != 2:
            raise ValueError(f"{label}: passport must be format 2")
        source = Path(__file__).with_name("schemas") / "core-passport-2.schema.json"
        validator = Draft202012Validator(json.loads(source.read_bytes()))
        for issue in validator.iter_errors(data):
            fields = list(map(str, issue.absolute_path))
            if issue.validator == "required":
                fields.extend(sorted(set(issue.validator_value) - issue.instance.keys()))
            elif issue.validator == "additionalProperties":
                fields.append("unknown field")
            path = ".".join(fields) or "passport"
            raise ValueError(f"{label} {path}: invalid field ({issue.validator}), expected format 2")
        return cls(version, dict(data["reads"]), data["sdk"], tuple(data["plugin_sdk_majors"]), tuple(data["events"]["sends"]))


@dataclass(frozen=True)
class Dependency:
    """A plugin another needs, and the versions of it that will do."""

    id: str
    versions: str
    optional: bool = False
    name: str | None = None

    def matches(self, provider: PluginPassport) -> bool:
        """An optional connection also binds the public name used for navigation."""
        return (
            self.id == provider.id
            and (not self.optional or (self.name is not None and self.name == provider.name))
            and within(provider.version, self.versions)
        )


@dataclass(frozen=True)
class PluginPassport:
    """What a plugin says of itself, as compatibility needs it."""

    id: str
    version: str
    maxitor: str
    sdk: int | None
    formats: Mapping[str, int] = field(default_factory=dict)
    dependencies: tuple[Dependency, ...] = ()
    extension_requirements: tuple[ExtensionRequirement, ...] = ()
    name: str | None = None
    attachment_owners: tuple[str, ...] = ()
    references: ReferenceDeclarations = field(default_factory=ReferenceDeclarations)

    @classmethod
    def of(cls, document: Mapping[str, Any]) -> PluginPassport:
        """From a passport as ``checks.read_plugin`` answers it; formats default to the passport's own."""
        edges = tuple(document.get("dependencies") or ())
        formats = dict(document.get("formats") or {"plugin-passport": int(document["passport"])})
        return cls(
            id=str(document["id"]),
            version=str(document["version"]),
            maxitor=str(document["requires"]["maxitor"]),
            sdk=int(document["sdk"]) if document.get("sdk") is not None else None,
            formats=formats,
            name=document.get("name"),
            attachment_owners=tuple(document.get("attachment_owners", ())),
            references=reference_declarations(document),
            dependencies=tuple(
                Dependency(
                    str(d["id"]), str(d["version"]),
                    optional=formats.get("plugin-passport") in (6, 7) and d.get("optional") is True,
                    name=d.get("name"),
                )
                for d in edges
                if "id" in d
            ),
            extension_requirements=tuple(
                ExtensionRequirement(str(d["extension"]), str(d["version"])) for d in edges if "extension" in d
            ),
        )

    @property
    def label(self) -> str:
        """``io.github.acme.tags 2.1.0``."""
        return f"{self.id} {self.version}"


@dataclass(frozen=True)
class Refusal:
    """One conflict: its kind, the sides it involves, and a sentence that names them."""

    kind: Kind
    sides: tuple[str, ...]
    message: str
    extension: str | None = None
    required: str | None = None
    actual: str | None = None


@dataclass(frozen=True)
class Change:
    """Installing or upgrading ``plugin``, or removing the plugin ``removed``."""

    action: Literal["install", "upgrade", "remove"]
    plugin: PluginPassport | None = None
    removed: str | None = None


def inventory(extensions: Iterable[ExtensionRelease]) -> dict[str, ExtensionRelease]:
    """Materialize the independent extension namespace once, refusing ambiguous releases."""
    result = {}
    for item in extensions:
        if item.id in result:
            raise ValueError(f"duplicate extension {item.id}")
        result[item.id] = item
    return result


def event_refusals(older: Mapping[str, Any], newer: Mapping[str, Any]) -> tuple[Refusal, ...]:
    """Apply the major release rule to a pair of saved public contracts."""
    changes = contract_changes(older, newer)
    if Version(newer["version"]).major > Version(older["version"]).major:
        return ()
    writer = older["producer"]
    sides = (f"{writer} {older['version']}", f"{writer} {newer['version']}")
    return tuple(
        Refusal("event_contract", sides, f"{sides[0]} to {sides[1]} requires a major release: {change}")
        for change in changes
    )


def extension_refusals(
    label: str,
    requirements: Iterable[ExtensionRequirement],
    available: Mapping[str, ExtensionRelease],
    *,
    inventory_name: str = "installed",
) -> list[Refusal]:
    """Share the exact same decision between offline checks, plugin admission and setup."""
    issues = []
    for requirement in requirements:
        key, spec = requirement.extension, requirement.versions
        release = available.get(key)
        if release is not None and within(release.version, spec):
            continue
        actual = release.version if release else None
        observed = f"{inventory_name} {actual}" if release else "missing"
        issues.append(
            Refusal(
                "extension_range" if release else "extension_missing",
                (label, key),
                f"{label} requires {key} {spec}, {observed}",
                key,
                spec,
                actual,
            )
        )
    return issues


def decide(
    core: CorePassport, plugins: Iterable[PluginPassport], *, extensions: Iterable[ExtensionRelease] = ()
) -> list[Refusal]:
    """Decide the whole set with plugin and extension identities kept separate."""
    return _decide(core, plugins, inventory(extensions))


def build_refusals(core: CorePassport, plugin: PluginPassport) -> list[Refusal]:
    """Check a draft before installation, without requiring its optional local inventory."""
    return _formats(core, plugin) + _core_range(core, plugin) + _sdk_major(core, plugin)


def _decide(
    core: CorePassport, plugins: Iterable[PluginPassport], releases: Mapping[str, ExtensionRelease]
) -> list[Refusal]:
    """
    AI-CORE-BEGIN
    ROLE: Decide a whole set of plugins against one core.
    CONTRACT: Empty when everything fits; otherwise every refusal, each naming every side of its conflict.
    AI-CORE-END
    """
    plugins = list(plugins)
    refusals: list[Refusal] = []
    for release in releases.values():
        if release.core is not None and not within(core.version, release.core):
            name = f"{release.id} {release.version}"
            refusals.append(
                Refusal(
                    "core_range",
                    (name, f"maxitor {core.version}"),
                    f"{name} requires maxitor {release.core}, installed {core.version}",
                    release.id,
                    release.core,
                    core.version,
                )
            )
    refusals += _two_versions(plugins)
    by_id = {p.id: p for p in plugins}
    for plugin in plugins:
        refusals += build_refusals(core, plugin)
        refusals += _dependencies(plugin, by_id)
        refusals += extension_refusals(plugin.label, plugin.extension_requirements, releases)
    cycle = find_cycle(
        {
            p.id: [d.id for d in p.dependencies if d.id == p.id or (d.id in by_id and d.matches(by_id[d.id]))]
            for p in plugins
        }
    )
    if cycle is not None:
        refusals.append(
            Refusal(
                "cycle",
                tuple(dict.fromkeys(cycle)),
                f"the plugins depend on each other in a circle: {' → '.join(cycle)}",
            )
        )
    return refusals


def decide_change(
    core: CorePassport,
    installed: Iterable[PluginPassport],
    change: Change,
    *,
    extensions: Iterable[ExtensionRelease] = (),
) -> list[Refusal]:
    """
    AI-CORE-BEGIN
    ROLE: Decide one installation, upgrade or removal against the plugins already installed.
    CONTRACT: The set is decided as it would stand after the change; a refusal a removal or an upgrade causes in
        a dependent names the change too, so the reader sees which plugin breaks which.
    AI-CORE-END
    """
    releases = inventory(extensions)
    before = {p.id: p for p in installed}
    after = dict(before)
    if change.action == "remove":
        if change.removed is None:
            raise ValueError("a removal names the plugin it removes")
        after.pop(change.removed, None)
        cause = f"removing {before[change.removed].label}" if change.removed in before else f"removing {change.removed}"
    else:
        if change.plugin is None:
            raise ValueError("an installation or an upgrade names its plugin")
        old = before.get(change.plugin.id)
        if change.action == "install" and old is not None:
            return [
                Refusal(
                    "two_versions",
                    (old.label, change.plugin.label),
                    f"{change.plugin.id} is installed as {old.version}; installing {change.plugin.version} beside it would make two versions of one plugin — upgrade it instead",
                )
            ]
        after[change.plugin.id] = change.plugin
        cause = f"upgrading {old.label} to {change.plugin.version}" if old else f"installing {change.plugin.label}"
    refusals = _decide(core, after.values(), releases)
    if change.action == "install":
        return refusals
    return [_blamed(r, cause) if r.kind == "dependency" else r for r in refusals]


def _blamed(refusal: Refusal, cause: str) -> Refusal:
    """A dependent's refusal, said as what the change does to it."""
    return Refusal(refusal.kind, (*refusal.sides, cause), f"{cause} breaks a dependent: {refusal.message}")


def _two_versions(plugins: Sequence[PluginPassport]) -> list[Refusal]:
    seen: dict[str, list[str]] = {}
    for plugin in plugins:
        seen.setdefault(plugin.id, []).append(plugin.version)
    return [
        Refusal(
            "two_versions",
            tuple(f"{plugin_id} {v}" for v in versions),
            f"{plugin_id} is there twice, as {' and '.join(versions)}: one installation holds one version of a plugin",
        )
        for plugin_id, versions in seen.items()
        if len(versions) > 1
    ]


def _formats(core: CorePassport, plugin: PluginPassport) -> list[Refusal]:
    refusals = []
    for kind, written in plugin.formats.items():
        read = list(core.reads.get(kind, ()))
        if written not in read:
            reads = ", ".join(str(f) for f in read) or "none"
            refusals.append(
                Refusal(
                    "format",
                    (plugin.label, f"maxitor {core.version}"),
                    f"{plugin.label} writes its {kind} in format {written}; maxitor {core.version} reads {kind} in format {reads}",
                )
            )
    return refusals


def _core_range(core: CorePassport, plugin: PluginPassport) -> list[Refusal]:
    if within(core.version, plugin.maxitor):
        return []
    return [
        Refusal(
            "core_range",
            (plugin.label, f"maxitor {core.version}"),
            f"{plugin.label} needs maxitor {plugin.maxitor}; this core is maxitor {core.version}",
        )
    ]


def _sdk_major(core: CorePassport, plugin: PluginPassport) -> list[Refusal]:
    majors = core.plugin_sdk_majors or (core.sdk,)
    if plugin.sdk in majors and (plugin.formats.get("plugin-passport") not in (5, 6, 7) or plugin.sdk == 2):
        return []
    built = f"SDK {plugin.sdk}" if plugin.sdk is not None else "no SDK major in its passport"
    return [
        Refusal(
            "sdk_major",
            (plugin.label, f"maxitor {core.version}"),
            f"{plugin.label} is built with {built}; maxitor {core.version} is built with SDK {core.sdk}",
        )
    ]


def _dependencies(plugin: PluginPassport, by_id: Mapping[str, PluginPassport]) -> list[Refusal]:
    refusals = []
    names = {edge.name for edge in plugin.dependencies if edge.optional}
    for needed in plugin.dependencies:
        if needed.optional or needed.id == plugin.id:
            continue
        present = by_id.get(needed.id)
        if present is None:
            refusals.append(
                Refusal(
                    "dependency",
                    (plugin.label, needed.id),
                    f"{plugin.label} needs {needed.id} {needed.versions}, and {needed.id} is not installed",
                )
            )
        elif not needed.matches(present):
            refusals.append(
                Refusal(
                    "dependency",
                    (plugin.label, present.label),
                    f"{plugin.label} needs {needed.id} {needed.versions}, and {present.label} is installed",
                )
            )
        elif present.name and plugin.formats.get("plugin-passport") in (6, 7):
            if present.name == plugin.name or present.name in names:
                refusals.append(Refusal(
                    "dependency", (plugin.label, present.label),
                    f"{plugin.label} has an ambiguous dependency name {present.name} for {present.id}",
                ))
            names.add(present.name)
    if not refusals:
        for name in plugin.attachment_owners:
            if name not in names:
                refusals.append(Refusal(
                    "dependency", (plugin.label, name), f"{plugin.label} attaches to undeclared dependency {name}",
                ))
    if not refusals and plugin.references.uses:
        refusals.extend(_reference_refusals(plugin, by_id))
    return refusals


def _reference_refusals(plugin: PluginPassport, by_id: Mapping[str, PluginPassport]) -> list[Refusal]:
    """An incompatible optional use stays inactive. A required use must fit the selected release."""
    optional = {edge.id for edge in plugin.dependencies if edge.optional}
    refusals = []
    for use in plugin.references.uses:
        owner = by_id.get(use.owner)
        status = reference_status(plugin, use, owner)
        if status == "compatible" or (status != "undeclared" and use.owner in optional):
            continue
        label = owner.label if owner else use.owner
        refusals.append(Refusal(
            "dependency", (plugin.label, label),
            f"{plugin.label} references {use.source}.{use.relation} to {label} target {use.target}: {status}",
        ))
    return refusals


def within(version: str, versions: str) -> bool:
    """Whether ``version`` is one of ``versions``; a malformed one never is."""
    try:
        return SpecifierSet(versions).contains(Version(version), prereleases=True)
    except (InvalidSpecifier, InvalidVersion):
        return False
