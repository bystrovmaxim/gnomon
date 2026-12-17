"""Compare the exported validation schema of an action with the public SDK inputs."""

from typing import Any

from pydantic import BaseModel

from maxitor_plugin_sdk.events.contract_changes import compatible_payload
from maxitor_plugin_sdk.events.received_any_event import ReceivedAnyEvent
from maxitor_plugin_sdk.events.received_event import ReceivedEvent

type Document = dict[str, Any]
EVENTS_ROLE = "maxitor_plugin_sdk.events.events_role.EventsRole"


def schemas(schema: Document) -> list[Document]:
    """Resolve a closed receiver or a one-argument action wrapping a union of receivers."""
    definitions = schema.get("$defs", {})
    node = {k: v for k, v in schema.items() if k != "$defs"}
    if node.get("required") in (["event"], ["delivery"]):
        key = node["required"][0]
        if node.get("additionalProperties") is not False or list(node["properties"]) != [key]:
            raise ValueError("receiver envelope must be closed")
        node = node["properties"][key]
    branches = node.get("anyOf", node.get("oneOf", [node]))
    result = []
    for branch in branches:
        if "$ref" in branch:
            branch = _reference(branch, definitions)
        result.append({**branch, **({"$defs": definitions} if definitions else {})})
    return result


def _reference(schema: Document, definitions: Document) -> Document:
    prefix = "#/$defs/"
    ref = schema["$ref"]
    if not ref.startswith(prefix) or ref[len(prefix) :] not in definitions:
        raise ValueError("unknown envelope field reference")
    definition: Document = definitions[ref[len(prefix) :]]
    return definition


def _shape(schema: Document, definitions: Document, depth: int = 0) -> Document:
    """Ignore annotations and definition names. Preserve field names and every constraint."""
    if depth > 32:
        raise ValueError("deep or recursive envelope reference")
    if "$ref" in schema:
        schema = {**_reference(schema, definitions), **schema}
    result = {}
    for key, value in schema.items():
        if key in {"title", "description", "examples", "default", "deprecated", "readOnly", "$defs", "$ref"}:
            continue
        if key == "properties":
            value = {k: _shape(v, definitions, depth + 1) for k, v in value.items()}
        elif key in {"items", "additionalProperties"} and isinstance(value, dict):
            value = _shape(value, definitions, depth + 1)
        elif key in {"anyOf", "oneOf", "prefixItems"}:
            value = [_shape(v, definitions, depth + 1) for v in value]
        elif key == "required":
            value = sorted(value)
        result[key] = value
    return result


def shape(schema: Document) -> Document:
    return _shape(schema, schema.get("$defs", {}))


def accepts(schema: Document, payload: Document | None) -> bool:
    """A wildcard requires the complete JSON envelope. A named input can project optional additions."""
    if payload is None:
        return shape(schema) == shape(ReceivedAnyEvent.model_json_schema())
    actual = shape(schema)
    expected = shape(ReceivedEvent[BaseModel].model_json_schema())
    fields = actual.get("properties", {}).pop("fields", None)
    expected["properties"].pop("fields")
    return actual == expected and fields is not None and compatible_payload(fields, shape(payload))


def inputs(receiver: Document, name: str, path: str) -> list[Document]:
    if not receiver.get("action") or receiver.get("roles") != [EVENTS_ROLE]:
        raise ValueError(f"{path}: receiver action must require only EventsRole")
    if receiver.get("path") != path or receiver.get("route") != f"/p/{name}/api/{{organization}}{path}":
        raise ValueError(f"{path}: wrong receiver route")
    return schemas(receiver["envelope"])
