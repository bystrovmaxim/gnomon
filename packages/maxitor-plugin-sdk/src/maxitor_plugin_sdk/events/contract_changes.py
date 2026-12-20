"""Compare a writer's public event evidence and project already validated additions for older receivers."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from typing import Any

from jsonschema import Draft202012Validator

type Contract = Mapping[str, Any]


def _shape(schema: Contract) -> dict[str, Any]:
    """Only validation keywords participate in the comparison. Object fields are checked separately."""
    annotations = {"title", "description", "examples", "default", "deprecated", "readOnly"}
    return {key: value for key, value in schema.items() if key not in annotations | {"properties", "required", "$defs"}}


def _schema_changes(before: Contract, after: Contract, path: str) -> Iterator[str]:
    if _shape(before) != _shape(after):
        yield f"{path}: wire type or constraint changed"
    old_fields = before.get("properties", {})
    new_fields = after.get("properties", {})
    for key in sorted(old_fields):
        field = f"{path}.{key}"
        if key not in new_fields:
            yield f"{field}: field removed"
        else:
            yield from _schema_changes(old_fields[key], new_fields[key], field)
    for key in sorted(set(after.get("required", ())) - set(before.get("required", ()))):
        yield f"{path}.{key}: field now required"
    for key, definition in sorted(before.get("$defs", {}).items()):
        if key not in after.get("$defs", {}):
            yield f"{path}.$defs.{key}: definition removed"
        else:
            yield from _schema_changes(definition, after["$defs"][key], f"{path}.$defs.{key}")


def payload_problem(receiver: Contract, source: Contract) -> str | None:
    """Identify the first field preventing the receiver from reading every projected event."""
    change = next(_schema_changes(receiver, source, "fields"), None)
    if change:
        return change
    missing = set(receiver.get("required", ())) - set(source.get("required", ()))
    return f"fields.{min(missing)}: field no longer required" if missing else None


def compatible_payload(receiver: Contract, source: Contract) -> bool:
    """A named input may omit later optional fields, never a required field or constraint."""
    return payload_problem(receiver, source) is None


def _pairs(event: Contract) -> set[tuple[str, str]]:
    return {(pair["channel"], pair["level"]) for pair in event["pairs"]}


def contract_changes(older: Contract, newer: Contract) -> tuple[str, ...]:
    """List incompatible changes even for a major upgrade, without mutating either release."""
    if older["producer"] != newer["producer"]:
        raise ValueError("event releases must have the same producer")
    changes = []
    for name, before in sorted(older["events"].items()):
        after = newer["events"].get(name)
        if after is None:
            changes.append(f"{name}: event removed")
            continue
        if before["organization"] != after["organization"]:
            changes.append(f"{name}: organization binding changed")
        changes.extend(_schema_changes(before["payload"], after["payload"], name))
        for channel, level in sorted(_pairs(before) - _pairs(after)):
            changes.append(f"{name}: allowed pair {channel}/{level} removed")
    return tuple(changes)


def _supported(value: Any, schema: Contract, definitions: Contract) -> Any:
    """Narrow declared objects, including objects nested in arrays and optional local types."""
    if "$ref" in schema:
        schema = definitions[schema["$ref"].removeprefix("#/$defs/")]
    for keyword in ("anyOf", "oneOf"):
        variants = [item for item in schema.get(keyword, ()) if item.get("type") != "null"]
        if value is not None and len(variants) == 1:
            return _supported(value, variants[0], definitions)
    if isinstance(value, list) and "items" in schema:
        return [_supported(item, schema["items"], definitions) for item in value]
    if isinstance(value, dict) and "properties" in schema:
        fields = schema["properties"]
        return {key: _supported(item, fields[key], definitions) for key, item in value.items() if key in fields}
    return value


def project_payload(payload: Contract, source: Contract, receiver: Contract | None) -> dict[str, Any]:
    """Validate all source fields first. Only an event-name wildcard uses no typed receiver schema."""
    original = dict(payload)
    Draft202012Validator(source).validate(original)
    if receiver is None:
        return original
    selected: dict[str, Any] = _supported(original, receiver, receiver.get("$defs", {}))
    Draft202012Validator(receiver).validate(selected)
    return selected
