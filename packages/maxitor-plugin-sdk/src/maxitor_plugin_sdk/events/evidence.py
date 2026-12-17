"""Match graph 2.1 payloads, offers and adapter registrations to the release passport."""

import json
from collections.abc import Mapping, Sequence
from functools import cache
from itertools import product
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from maxitor_plugin_sdk.events.envelope import inputs
from maxitor_plugin_sdk.events.journal_policy import check_journal
from maxitor_plugin_sdk.events.projection import canonical

type Document = dict[str, Any]
MEMBER = "event-contract.json"


@cache
def _validator() -> Draft202012Validator:
    path = Path(__file__).parents[1] / "schemas/event-contract-1.schema.json"
    return Draft202012Validator(json.loads(path.read_bytes()))


@cache
def _wire_meta_schema() -> Draft202012Validator:
    return Draft202012Validator(Draft202012Validator.META_SCHEMA)


def _wire_schema(key: str, payload: Document) -> None:
    """Reject dangling field references and impossible required names before compatibility checks."""
    if not _wire_meta_schema().is_valid(payload):
        raise ValueError(f"{key}: invalid payload schema")
    definitions = payload.get("$defs", {})
    pending = [payload, *definitions.values()]
    while pending:
        node = pending.pop()
        if "$ref" in node and node["$ref"].removeprefix("#/$defs/") not in definitions:
            raise ValueError(f"{key}: unresolved local type")
        if set(node.get("required", [])) - node.get("properties", {}).keys():
            raise ValueError(f"{key}: unknown required field")
        pending.extend(node.get("properties", {}).values())
        for option in ("anyOf", "oneOf", "prefixItems"):
            pending.extend(node.get(option, ()))
        for option in ("items", "additionalProperties"):
            if isinstance(node.get(option), dict):
                pending.append(node[option])


def _offers(producer: str, sends: Sequence[Mapping[str, Any]], contract: Document) -> None:
    expected: dict[str, set[tuple[str, str]]] = {}
    catalog = contract["catalog"]
    for offer in sends:
        key = f"{producer}:{offer['event']}"
        if key not in catalog or catalog[key]["organization"] != offer.get("organization_field", "address"):
            raise ValueError(f"events.sends: missing {key} or wrong organization_field")
        expected.setdefault(key, set()).update(product(offer["channels"], offer["levels"]))
    for key, event in catalog.items():
        if key != event["qualified_name"] or not key.startswith(producer + ":"):
            raise ValueError("catalog: inconsistent qualified_name")
        _wire_schema(key, event["payload"])
        binding = event["organization"]
        if producer == "core":
            field = event["payload"]["properties"].get(binding, {})
            if binding != "organization_id" or field.get("type") != "string":
                raise ValueError(f"{key}: missing organization_field")
        elif binding != "address":
            raise ValueError(f"{key}: invalid organization binding")
        pairs = {(p["channel"], p["level"]) for p in event["pairs"]}
        if pairs != expected.get(key, set()):
            raise ValueError(f"events.sends: inconsistent pairs for {key}")
    if contract["events"] != {key: catalog[key] for key in expected}:
        raise ValueError("events.sends: public evidence does not match the catalog")


def _receivers(passport: Mapping[str, Any], dist: str, receivers: Document) -> None:
    events = passport.get("events", {})
    expected: dict[str, set[bytes]] = {}
    for rule in events.get("receives", []):
        selectors = {k: sorted(rule[k]) if rule[k] != "any" else "any" for k in ("channels", "levels")}
        for name in ["any"] if rule["events"] == "any" else rule["events"]:
            selector = {"writer": rule["from"], "event": name, **selectors}
            expected.setdefault(rule["receiver"], set()).add(canonical(selector))
    if "journal" in events:
        expected[events["journal"]["receiver"]] = {canonical({"scope": "organization"})}
    if set(receivers) != set(expected) or len({r["action"] for r in receivers.values()}) != len(expected):
        raise ValueError("receivers: missing or unexpected action")
    for path, receiver in receivers.items():
        if {canonical(r) for r in receiver["subscriptions"]} != expected[path]:
            raise ValueError(f"receivers: inconsistent subscriptions for {path}")
        _wire_schema(path, receiver["envelope"])
        alternatives = inputs(receiver, passport["name"], path)
        if "journal" in events:
            check_journal(passport, dist, alternatives)


def validate_contract(
    contract: Document,
    producer: str,
    version: str,
    sends: Sequence[Mapping[str, Any]],
    *,
    passport: Mapping[str, Any] | None = None,
    dist: str = "",
) -> None:
    """Never infer an ordinary offer from membership of the capture catalog."""
    issue = next(_validator().iter_errors(contract), None)
    if issue:
        raise ValueError(f"{producer} {version} {MEMBER}: invalid {issue.json_path}")
    if (contract["producer"], contract["version"]) != (producer, version):
        raise ValueError(f"{producer} {version} {MEMBER}: wrong producer or version")
    try:
        _offers(producer, sends, contract)
        _receivers(passport or {}, dist, contract["receivers"])
    except (ValueError, RecursionError) as error:
        raise ValueError(f"{producer} {version} {MEMBER}: {error}") from None
