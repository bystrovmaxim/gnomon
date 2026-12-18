"""One decision for subscribing to present releases and for selecting a delivery input."""

from collections.abc import Mapping, Sequence
from itertools import combinations, product
from typing import Any

from packaging.specifiers import SpecifierSet

from maxitor_plugin_sdk.events.envelope import accepts, inputs
from maxitor_plugin_sdk.events.journal_policy import check_journal
from maxitor_plugin_sdk.events.release import Release

type Document = dict[str, Any]
DIMENSIONS = ("events", "channels", "levels")


def _intersect(a: Any, b: Any) -> bool:
    return a == "any" or b == "any" or bool(set(a).intersection(b))


def _overlap(first: Document, second: Document) -> bool:
    return first["from"] == second["from"] and all(_intersect(first[key], second[key]) for key in DIMENSIONS)


def select_input(
    rules: Sequence[Document], writer: str, event: str, channel: str, level: str
) -> tuple[str, str] | None:
    """Collapse matches before projecting fields. A wildcard on the event name alone selects full input."""
    match = {"from": writer, "events": [event], "channels": [channel], "levels": [level]}
    found = [rule for rule in rules if _overlap(rule, match)]
    if not found:
        return None
    paths = {rule["receiver"] for rule in found}
    if len(paths) != 1:
        raise ValueError(f"{writer}: overlapping receivers")
    return paths.pop(), "any" if any(rule["events"] == "any" for rule in found) else "named"


def _matches(rule: Document, events: Document, writer: str) -> list[Document | None]:
    """Every explicit tuple must exist in one real offer, never in a product across offers."""
    named = rule["events"] != "any"
    requested = rule["events"] if named else [None]
    result = []
    for name in requested:
        key = f"{writer}:{name}"
        if named and key not in events:
            raise ValueError(f"events: no public offer for {name}")
        choices = [events[key]] if named else list(events.values())
        pairs = {(p["channel"], p["level"]) for item in choices for p in item["pairs"]}
        channels, levels = (rule[k] if rule[k] != "any" else [None] for k in ("channels", "levels"))
        for channel, level in product(channels, levels):
            if channel is None and level is None:
                continue
            if not any(channel in (None, c) and level in (None, offered) for c, offered in pairs):
                raise ValueError(f"channels/levels: no {name or 'any'} offer for {channel or 'any'}/{level or 'any'}")
        result.append(events[key]["payload"] if named else None)
    return result


def _sources(passport: Mapping[str, Any], rule: Document, writers: Sequence[Release]) -> list[Release]:
    writer = rule["from"]
    ranges = {
        edge["id"]: edge["version"]
        for edge in passport.get("dependencies", ())
        if "id" in edge and not edge.get("optional")
    }
    ranges["core"] = passport["requires"]["maxitor"]
    if writer not in ranges or writer == passport["id"]:
        raise ValueError(f"from: {writer} must be the core or a direct dependency")
    versions = SpecifierSet(ranges[writer])
    known = [w for w in writers if w.producer == writer and versions.contains(w.version, prereleases=True)]
    if not known:
        raise ValueError(f"from: missing {writer} in range {versions}")
    return known


def _accepted(rule: Document, source: Release, alternatives: list[Document]) -> set[int]:
    used = set()
    try:
        for payload in _matches(rule, source.contract["events"], source.producer):
            fits = {i for i, schema in enumerate(alternatives) if accepts(schema, payload)}
            if not fits:
                raise ValueError(f"{rule['receiver']}: incompatible envelope")
            used.update(fits)
    except ValueError as error:
        raise ValueError(f"{source.producer} {source.version}: {error}") from None
    return used


def _ordinary(
    passport: Mapping[str, Any], rules: list[Document], bindings: Mapping[str, Document], writers: Sequence[Release]
) -> None:
    for rule in rules:
        for field in DIMENSIONS:
            if not rule.get(field):
                raise ValueError(f"{rule['from']}: empty {field}")
    for first, second in combinations(rules, 2):
        if first["receiver"] != second["receiver"] and _overlap(first, second):
            raise ValueError(f"{first['from']}: overlapping subscriptions use different receivers")
    for path, receiver in bindings.items():
        alternatives = inputs(receiver, passport["name"], path)
        used = set()
        for rule in (r for r in rules if r["receiver"] == path):
            for source in _sources(passport, rule, writers):
                used.update(_accepted(rule, source, alternatives))
        if len(used) != len(alternatives):
            raise ValueError(f"{path}: undeclared envelope alternative")


def check_subscriptions(
    passport: Mapping[str, Any], bindings: Mapping[str, Document], writers: Sequence[Release], *, distribution: str = ""
) -> None:
    """Review only public contracts, independently of installation and grant state."""
    events = passport.get("events", {})
    rules = events.get("receives", [])
    journal = events.get("journal")
    try:
        expected = {journal["receiver"]} if journal else {rule["receiver"] for rule in rules}
        if set(bindings) != expected or len({b["action"] for b in bindings.values()}) != len(bindings):
            raise ValueError("missing, unexpected or duplicate receiver action")
        if journal:
            path = journal["receiver"]
            check_journal(passport, distribution, inputs(bindings[path], passport["name"], path))
        else:
            _ordinary(passport, rules, bindings, writers)
    except ValueError as error:
        raise ValueError(f"{passport['id']} {passport['version']} events: {error}") from None
