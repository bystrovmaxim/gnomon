# packages/maxitor/maxitor-web/maxitor/web/plugin_check.py
"""Check a plugin project against a specific installed or local core build without running either package."""

from __future__ import annotations

import argparse
import ast
import json
import sys
import tomllib
from collections.abc import Sequence
from hashlib import sha256
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator
from maxitor_plugin_sdk.checks import passport_problems, read_plugin
from maxitor_plugin_sdk.compat import (
    CorePassport,
    PluginPassport,
    build_refusals,
    decide,
    extension_refusals,
    inventory,
)
from maxitor_plugin_sdk.core_target import select_core
from maxitor_plugin_sdk.events.catalog import PLUGIN, PluginWheel, check_sdk, read_json, review_wheel
from maxitor_plugin_sdk.events.evidence import MEMBER, validate_contract
from maxitor_plugin_sdk.events.inventory import Inventory, checked_writers, read_catalogs
from maxitor_plugin_sdk.events.projection import project
from maxitor_plugin_sdk.events.release import Release
from maxitor_plugin_sdk.events.subscription import review_subscriptions
from maxitor_plugin_sdk.events.subscription_review import SubscriptionReview
from maxitor_plugin_sdk.extensions.files import open_wheel
from maxitor_plugin_sdk.extensions.passport import DOCUMENT
from maxitor_plugin_sdk.extensions.release import Release as ExtensionRelease
from maxitor_plugin_sdk.plugin_requirements import check_separate_plugins
from maxitor_plugin_sdk.references import reference_status
from packaging.version import Version


def domain_problems(package: Path) -> list[str]:
    """
    Every domain class of the plugin that declares no ``events``.

    A domain is a class whose base is named ``BaseDomain``; its body must assign ``events``, an empty tuple
    included, so the plugin writes only typed events.
    """
    problems: list[str] = []
    for source in sorted(package.rglob("*.py")):
        try:
            tree = ast.parse(source.read_text(encoding="utf-8"), filename=str(source))
        except SyntaxError as error:
            problems.append(f"{source.relative_to(package.parent)}: not Python ({error.msg})")
            continue
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.ClassDef)
                and any(_named(base) == "BaseDomain" for base in node.bases)
                and not _declares_events(node)
            ):
                problems.append(f"{source.relative_to(package.parent)}: the domain {node.name} declares no events")
    return problems


def _named(base: ast.expr) -> str:
    """The name a base class is written with: ``BaseDomain`` or ``x.BaseDomain``."""
    if isinstance(base, ast.Name):
        return base.id
    if isinstance(base, ast.Attribute):
        return base.attr
    return ""


def _declares_events(cls: ast.ClassDef) -> bool:
    for statement in cls.body:
        targets = (
            statement.targets
            if isinstance(statement, ast.Assign)
            else [statement.target]
            if isinstance(statement, ast.AnnAssign)
            else []
        )
        if any(isinstance(t, ast.Name) and t.id == "events" for t in targets):
            return True
    return False


def _releases(items: Sequence[str]) -> list[ExtensionRelease]:
    """Simulate only the releases the author supplies on this invocation."""
    fields = DOCUMENT["properties"]
    keys = Draft202012Validator(fields["id"])
    versions = Draft202012Validator(fields["version"])
    found = {}
    for item in items:
        key, _, value = item.partition("=")
        if not keys.is_valid(key) or not versions.is_valid(value):
            raise LookupError("expected --extension id=x.y.z with a valid extension identifier")
        if key in found:
            raise LookupError(f"duplicate --extension {key}")
        found[key] = ExtensionRelease(key, value)
    return list(found.values())


def _contract(path: Path, passport: dict[str, Any], dist: str) -> dict[str, Any] | None:
    """Use exported data only. Never execute an author's project to discover its routes."""
    member = next((path / "src").glob("*/maxitor-plugin.yaml")).with_name(MEMBER)
    try:
        if member.is_file():
            contract = read_json(member.read_bytes())
        elif "events" not in passport and not (path / "graph.json").exists():
            # A source tree may precede its first export. An SDK 2 wheel must always carry the projection.
            return None
        else:
            contract = project(json.loads((path / "graph.json").read_bytes()), passport["version"])
    except (OSError, KeyError, TypeError):
        raise ValueError(f"{passport['id']} {passport['version']}: missing or invalid graph.json or {MEMBER}") from None
    validate_contract(contract, passport["id"], passport["version"], passport.get("events", {}).get("sends", []),
                      passport=passport, dist=dist)
    return contract


def _reference_owners(paths: Sequence[Path], catalog: Inventory) -> list[PluginWheel]:
    """Read the exact local evidence once, without selecting or importing an optional plugin."""
    known = {(item.producer, Version(item.version)): item.digest for item in catalog.writers}
    owners = []
    for path in paths:
        try:
            raw = path.read_bytes()
        except OSError:
            raise ValueError(f"cannot read reference owner wheel {path.name}") from None
        with open_wheel(raw) as archive:
            passports = [name for name in archive.namelist() if name.count("/") == 1 and name.endswith("/" + PLUGIN)]
            if len(passports) != 1:
                raise ValueError(f"{path.name}: expected exactly one {PLUGIN}")
            reviewed = review_wheel(archive, passports[0])
        document = reviewed.passport
        if passport_problems(document) or document["version"] != reviewed.version:
            raise ValueError(f"{path.name}: inconsistent plugin passport")
        key = document["id"], Version(reviewed.version)
        digest = sha256(raw).hexdigest()
        if known.setdefault(key, digest) != digest:
            raise ValueError(f"{document['id']} {reviewed.version}: conflicting wheel digest")
        owners.append(reviewed)
    return owners


def _required_plugins(
    core: CorePassport, plugin: PluginPassport, peers: Sequence[PluginPassport], diagnostics: list[str] | None,
) -> list[PluginPassport]:
    """Use optional releases as reference evidence without selecting them for installation."""
    required = []
    for edge in plugin.dependencies:
        choices = [peer for peer in peers if peer.id == edge.id]
        selected = max((peer for peer in choices if edge.matches(peer)), key=lambda peer: Version(peer.version), default=None)
        if selected and not edge.optional:
            required.append(selected)
        if diagnostics is None:
            continue
        for use in plugin.references.uses:
            if use.owner != edge.id:
                continue
            status = reference_status(plugin, use, selected or next(iter(choices), None))
            if selected and build_refusals(core, selected):
                status = "incompatible"
            verdict: str = "unchecked (no owner evidence)" if status == "missing" else status
            if edge.optional and status == "incompatible":
                verdict += " (optional use inactive)"
            diagnostics.append(
                f"{plugin.label} {use.source}.{use.relation} -> {edge.id} {edge.versions} {use.target}: {verdict}"
            )
    return required


def _event_problems(
    path: Path, passport: dict[str, Any], metadata: dict[str, Any], writers: Sequence[Release],
    diagnostics: list[SubscriptionReview] | None,
) -> list[str]:
    """Validate the exported routes and report optional subscriptions separately from refusals."""
    try:
        if passport["passport"] not in (6, 7):
            check_sdk(metadata.get("dependencies", []), passport)
        contract = _contract(path, passport, metadata["name"])
        if contract is not None:
            reviews = review_subscriptions(passport, contract["receivers"], writers, distribution=metadata["name"])
            if diagnostics is not None:
                diagnostics.extend(reviews)
    except ValueError as error:
        return [f"event_contract: {error}"]
    return []


def check(
    path: Path, core_version: str, *, core_wheel: Path | None = None, extensions: Sequence[str] = (),
    event_catalogs: Sequence[Path] = (), diagnostics: list[SubscriptionReview] | None = None,
    reference_owners: Sequence[Path] = (), reference_diagnostics: list[str] | None = None,
) -> list[str]:
    """Resolve the selected core, direct writers and both extension inventories offline."""
    target = select_core(core_version, core_wheel)
    catalog = read_catalogs(event_catalogs)
    releases = [*_releases(extensions), *catalog.active]
    writers = checked_writers([*catalog.writers, *([target.writer] if target.writer else [])])
    owners = _reference_owners(reference_owners, catalog)
    distributions = [*catalog.distributions, *((wheel.passport["id"], wheel.dist) for wheel in owners)]
    passport, problems = read_plugin(path, plugin_distributions=distributions)
    for package in sorted(p.parent for p in (path / "src").glob("*/maxitor-plugin.yaml")):
        problems += domain_problems(package)
    if passport is None:
        return problems

    plugin = PluginPassport.of(passport)
    peers = list(catalog.plugins)
    event_source = "events" in passport or passport["passport"] in (6, 7)
    metadata = tomllib.loads((path / "pyproject.toml").read_text())["project"] if owners or event_source else {}
    if owners:
        referenced = {use.owner for use in plugin.references.uses}
        for wheel in owners:
            check_separate_plugins(wheel.packages, [*distributions, (plugin.id, metadata["name"])])
            if wheel.passport["id"] in referenced:
                peers.append(PluginPassport.of(wheel.passport))
    dependencies = _required_plugins(target.passport, plugin, peers, reference_diagnostics)
    refusals = decide(target.passport, [plugin, *dependencies], extensions=releases)
    if catalog.selected is not None:
        refusals.extend(extension_refusals(plugin.label, plugin.extension_requirements,
                                           inventory(catalog.selected), inventory_name="selected"))
    problems.extend(f"{refusal.kind}: {refusal.message}" for refusal in refusals)
    if event_source:
        problems.extend(_event_problems(path, passport, metadata, writers, diagnostics))
    return problems


def main(argv: Sequence[str]) -> int:
    """Exit 2 for incorrect usage and 1 for an unreadable build or incompatible plugin."""
    parser = argparse.ArgumentParser(
        prog="maxitor plugin check", description="Check a plugin against a specific Maxitor build offline."
    )
    parser.add_argument("path", type=Path, help="the plugin folder containing pyproject.toml")
    parser.add_argument("--core", required=True, help="version of the target Maxitor distribution")
    parser.add_argument("--core-wheel", type=Path, help="local Maxitor wheel, required for a different version")
    parser.add_argument(
        "--extension",
        action="append",
        default=[],
        metavar="ID=VERSION",
        help="simulate an activated extension, once per identifier",
    )
    parser.add_argument("--event-catalog", type=Path, action="append", default=[], metavar="PATH",
                        help="offline writer wheels and extension versions, repeatable")
    parser.add_argument("--reference-owner", type=Path, action="append", default=[], metavar="PATH",
                        help="check a direct reference against a local owner wheel, repeatable")
    args = parser.parse_args(list(argv))
    try:
        diagnostics: list[SubscriptionReview] = []
        references: list[str] = []
        problems = check(args.path, args.core, core_wheel=args.core_wheel, extensions=args.extension,
                         event_catalogs=args.event_catalog, diagnostics=diagnostics,
                         reference_owners=args.reference_owner, reference_diagnostics=references)
    except LookupError as error:
        print(f"maxitor plugin check: {error}", file=sys.stderr)
        return 2
    except ValueError as error:
        print(f"maxitor plugin check: {error}", file=sys.stderr)
        return 1
    for message in references:
        print(message)
    for review in diagnostics:
        print(review.message)
    for problem in problems:
        print(problem)
    if not problems:
        print(f"the plugin fits maxitor {args.core}")
    return 1 if problems else 0
