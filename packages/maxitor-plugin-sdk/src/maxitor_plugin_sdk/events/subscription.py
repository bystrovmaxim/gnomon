"""One decision for subscribing to present releases and for selecting a delivery input."""

import json
from collections.abc import Mapping, Sequence
from functools import cache
from itertools import combinations, product
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator
from packaging.specifiers import SpecifierSet

from maxitor_plugin_sdk.events.contract_changes import payload_problem
from maxitor_plugin_sdk.events.envelope import inputs, local_inputs, shape
from maxitor_plugin_sdk.events.journal_policy import check_journal
from maxitor_plugin_sdk.events.release import Release
from maxitor_plugin_sdk.events.subscription_review import SubscriptionReview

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


@cache
def _rule_validator() -> Draft202012Validator:
    document = json.loads((Path(__file__).parents[1] / "schemas/plugin-passport-7.schema.json").read_bytes())
    return Draft202012Validator(document["$defs"]["eventReceive"])


def _offers(rule: Document, source: Release) -> tuple[tuple[str, str, str], ...]:
    """Every named event must cover all requested pairs in this exact release."""
    events = source.contract["events"]
    requested = rule["events"] if rule["events"] != "any" else [None]
    channels, levels = (rule[k] if rule[k] != "any" else [None] for k in ("channels", "levels"))
    matches = set()
    for name in requested:
        keys = [f"{source.producer}:{name}"] if name else events
        tuples = {
            (key.split(":", 1)[1], pair["channel"], pair["level"])
            for key in keys
            for pair in events.get(key, {}).get("pairs", ())
        }
        if not tuples and name:
            raise ValueError(f"events: no public offer for {name}")
        for channel, level in product(channels, levels):
            found = {t for t in tuples if channel in (None, t[1]) and level in (None, t[2])}
            if not found and (channel or level):
                raise ValueError(f"channels/levels: no {name or 'any'} offer for {channel or 'any'}/{level or 'any'}")
            matches.update(found)
    return tuple(sorted(matches))


def _compare(
    rule: Document, source: Release, branches: tuple[Document | None, ...]
) -> tuple[tuple[tuple[str, str, str], ...], set[int]]:
    matches = _offers(rule, source)
    if rule["events"] == "any":
        return matches, {i for i, fields in enumerate(branches) if fields is None}
    events = source.contract["events"]
    used: set[int] = set()
    for name in rule["events"]:
        payload = shape(events[f"{source.producer}:{name}"]["payload"])
        problems = {i: payload_problem(fields, payload) for i, fields in enumerate(branches) if fields is not None}
        fits = {i for i, problem in problems.items() if problem is None}
        if not fits:
            raise ValueError(f"{name}: incompatible envelope at {rule['receiver']}: {next(iter(problems.values()))}")
        used.update(fits)
    return matches, used


def _optional(
    ordinal: int, rule: Document, edge: Document, sources: list[Release], branches: tuple[Document | None, ...]
) -> list[SubscriptionReview]:
    writer, path = rule["from"], rule["receiver"]
    if not sources:
        return [SubscriptionReview(ordinal, writer, path, "pending", "provider contract unavailable")]
    results = []
    versions = SpecifierSet(edge["version"])
    for source in sources:
        try:
            if source.short_name != edge["name"]:
                raise ValueError(f"expected provider name {edge['name']}, found {source.short_name or 'unknown'}")
            if not versions.contains(source.version, prereleases=True):
                raise ValueError(f"version outside {edge['version']}")
            matches, _ = _compare(rule, source, branches)
            if not matches:
                raise ValueError("no matching public offers")
        except ValueError as error:
            results.append(
                SubscriptionReview(ordinal, writer, path, "incompatible", str(error), source.version, source.digest)
            )
        else:
            results.append(
                SubscriptionReview(ordinal, writer, path, "compatible", "", source.version, source.digest, matches)
            )
    return results


def review_optional_rule(
    ordinal: int, rule: Document, edge: Document, receiver: Document, subscriber_name: str, source: Release
) -> SubscriptionReview:
    """Recheck one admitted rule against its selected build without loading unrelated catalogs."""
    path = rule["receiver"]
    if not edge.get("optional") or edge["id"] != rule["from"] or source.producer != edge["id"]:
        raise ValueError("expected a direct optional event provider")
    branches = local_inputs(inputs(receiver, subscriber_name, path), path)
    if not any((fields is None) == (rule["events"] == "any") for fields in branches):
        raise ValueError(f"{path}: incompatible envelope kind")
    return _optional(ordinal, rule, edge, [source], branches)[0]


def _declared_edges(passport: Mapping[str, Any], rules: list[Document]) -> dict[str, Document]:
    """Validate every declaration before consulting the provider inventory."""
    edges = {edge["id"]: edge for edge in passport.get("dependencies", ()) if "id" in edge}
    edges["core"] = {"version": passport["requires"]["maxitor"]}
    for ordinal, rule in enumerate(rules):
        error = next(_rule_validator().iter_errors(rule), None)
        if error:
            raise ValueError(f"receives[{ordinal}] {'/'.join(map(str, error.absolute_path))}: {error.message}")
        writer = rule["from"]
        edge = edges.get(writer)
        if not edge or writer == passport["id"] or (edge.get("optional") and passport.get("passport") not in (6, 7)):
            raise ValueError(f"from: {writer} must be the core or a direct dependency")
    for first, second in combinations(rules, 2):
        if first["receiver"] != second["receiver"] and _overlap(first, second):
            raise ValueError(f"{first['from']}: overlapping subscriptions use different receivers")
    return edges


def _required_inputs(
    rule: Document, edge: Document, sources: list[Release], branches: tuple[Document | None, ...]
) -> set[int]:
    """Require every in-range release to fit and account for each accepted envelope alternative."""
    versions = SpecifierSet(edge["version"])
    known = [w for w in sources if versions.contains(w.version, prereleases=True)]
    if not known:
        raise ValueError(f"from: missing {rule['from']} in range {versions}")
    used: set[int] = set()
    for source in known:
        try:
            _, accepted = _compare(rule, source, branches)
        except ValueError as error:
            raise ValueError(f"{source.producer} {source.version}: {error}") from None
        used.update(accepted)
    return used


def _ordinary(
    passport: Mapping[str, Any], rules: list[Document], bindings: Mapping[str, Document], writers: Sequence[Release]
) -> tuple[SubscriptionReview, ...]:
    edges = _declared_edges(passport, rules)
    prepared = []
    for path, receiver in bindings.items():
        branches = local_inputs(inputs(receiver, passport["name"], path), path)
        declarations = [(i, rule) for i, rule in enumerate(rules) if rule["receiver"] == path]
        kinds = {rule["events"] == "any" for _, rule in declarations}
        offered = {fields is None for fields in branches}
        if kinds - offered:
            raise ValueError(f"{path}: incompatible envelope kind")
        if offered - kinds:
            raise ValueError(f"{path}: undeclared envelope alternative")
        prepared.append((path, branches, declarations))

    results = []
    for path, branches, declarations in prepared:
        used: set[int] = set()
        deferred: set[tuple[str, str]] = set()
        for ordinal, rule in declarations:
            writer = rule["from"]
            edge = edges[writer]
            sources = [w for w in writers if w.producer == writer]
            if edge.get("optional"):
                if rule["events"] == "any":
                    used.update(i for i, fields in enumerate(branches) if fields is None)
                else:
                    # One missing named input cannot justify an arbitrary number of extra branches.
                    deferred.update((writer, name) for name in rule["events"])
                results.extend(_optional(ordinal, rule, edge, sources, branches))
                continue
            used.update(_required_inputs(rule, edge, sources, branches))
        if len(branches) - len(used) > len(deferred):
            raise ValueError(f"{path}: undeclared envelope alternative")
    return tuple(sorted(results, key=lambda result: result.ordinal))


def review_subscriptions(
    passport: Mapping[str, Any], bindings: Mapping[str, Document], writers: Sequence[Release], *, distribution: str = ""
) -> tuple[SubscriptionReview, ...]:
    """Fail local or required checks and report optional compatibility without granting access."""
    events = passport.get("events", {})
    rules = events.get("receives", [])
    journal = events.get("journal")
    try:
        expected = {journal["receiver"]} if journal else {rule.get("receiver") for rule in rules}
        if set(bindings) != expected or len({b.get("action") for b in bindings.values()}) != len(bindings):
            raise ValueError("missing, unexpected or duplicate receiver action")
        if journal:
            path = journal["receiver"]
            check_journal(passport, distribution, inputs(bindings[path], passport["name"], path))
            return ()
        if not rules:
            return ()
        return _ordinary(passport, rules, bindings, writers)
    except ValueError as error:
        raise ValueError(f"{passport['id']} {passport['version']} events: {error}") from None


def check_subscriptions(
    passport: Mapping[str, Any], bindings: Mapping[str, Document], writers: Sequence[Release], *, distribution: str = ""
) -> None:
    """Preserve the error-only interface for existing callers."""
    review_subscriptions(passport, bindings, writers, distribution=distribution)
