"""Compare immutable release evidence without importing a writer or opening its wheel."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

import pytest
from jsonschema import ValidationError
from maxitor_plugin_sdk.compat import event_refusals
from maxitor_plugin_sdk.events.contract_changes import contract_changes, project_payload


def _release(writer: str) -> dict[str, Any]:
    name = f"{writer}:RenamedEvent"
    fields = {"title": {"type": "string", "minLength": 1}, "revision": {"type": "integer"}}
    pairs = [("business", "info"), ("business", "warning"), ("security", "info")]
    return {
        "producer": writer, "version": "1.2.0",
        "events": {name: {
            "qualified_name": name, "organization": "address",
            "payload": {"type": "object", "additionalProperties": False, "properties": fields, "required": ["title"]},
            "pairs": [{"channel": channel, "level": level} for channel, level in pairs],
        }},
    }


@pytest.mark.parametrize("writer", ["core", "org.notes"])
@pytest.mark.parametrize(("defect", "detail"), [
    ("event", "removed"), ("field", "revision"), ("wire", "title"), ("required", "revision"),
    ("channel", "security"), ("level", "warning"), ("pair", "business/info"),
    ("new_required", "owner"), ("constraint", "title"),
])
def test_breaking_change_requires_a_major_release(writer: str, defect: str, detail: str) -> None:
    older = _release(writer)
    newer = {**deepcopy(older), "version": "1.3.0"}
    name = f"{writer}:RenamedEvent"
    event = newer["events"][name]
    schema = event["payload"]
    if defect == "event":
        newer["events"].clear()
    elif defect == "field":
        del schema["properties"]["revision"]
    elif defect == "wire":
        schema["properties"]["title"] = {"type": "integer"}
    elif defect == "required":
        schema["required"].append("revision")
    elif defect == "new_required":
        schema["properties"]["owner"] = {"type": "string"}
        schema["required"].append("owner")
    elif defect == "constraint":
        schema["properties"]["title"]["minLength"] = 2
    else:
        event["pairs"].pop({"channel": 2, "level": 1, "pair": 0}[defect])
    changes = contract_changes(older, newer)
    assert any(detail in change and name in change for change in changes)
    refusal, = event_refusals(older, newer)
    assert refusal.kind == "event_contract"
    assert all(part in refusal.message for part in (detail, name, "1.2.0", "1.3.0", "major"))
    assert event_refusals(older, {**newer, "version": "2.0.0"}) == ()
    assert older == _release(writer)


@pytest.mark.parametrize("writer", ["core", "org.notes"])
def test_optional_field_event_channel_and_level_are_additive(writer: str) -> None:
    newer = _release(writer)
    older = {**deepcopy(newer), "version": "1.1.0"}
    name = f"{writer}:RenamedEvent"
    del older["events"][name]["payload"]["properties"]["revision"]
    older["events"][name]["pairs"] = older["events"][name]["pairs"][:1]
    newer["events"][f"{writer}:CreatedEvent"] = {**newer["events"][name], "qualified_name": f"{writer}:CreatedEvent"}
    assert contract_changes(older, newer) == ()
    assert event_refusals(older, newer) == ()


def test_projection_validates_before_narrowing_and_only_any_event_keeps_every_field() -> None:
    source = _release("core")["events"]["core:RenamedEvent"]["payload"]
    receiver = deepcopy(source)
    del receiver["properties"]["revision"]
    payload = {"title": "Review", "revision": 7}
    assert project_payload(payload, source, receiver) == {"title": "Review"}
    assert project_payload(payload, source, None) == payload
    assert payload["revision"] == 7
    with pytest.raises(ValidationError):
        project_payload({**payload, "revision": "7"}, source, receiver)
    with pytest.raises(ValidationError):
        project_payload({**payload, "unpublished": True}, source, None)
    with pytest.raises(ValidationError):
        project_payload(payload, source, {**receiver, "required": ["absent"]})


def test_optional_fields_inside_a_local_wire_type_project_to_the_older_payload() -> None:
    newer = _release("org.notes")
    schema = newer["events"]["org.notes:RenamedEvent"]["payload"]
    schema["$defs"] = {"Item": {"type": "object", "properties": {"title": {"type": "string"}}, "additionalProperties": False}}
    schema["properties"]["items"] = {"type": "array", "items": {"$ref": "#/$defs/Item"}}
    older = deepcopy(newer)
    schema["$defs"]["Item"]["properties"]["revision"] = {"type": "integer"}
    receiver = older["events"]["org.notes:RenamedEvent"]["payload"]
    assert not contract_changes(older, newer)
    data = {"title": "Review", "items": [{"title": "Item", "revision": 7}]}
    assert project_payload(data, schema, receiver)["items"] == [{"title": "Item"}]
    assert project_payload(data, schema, None)["items"] == [{"title": "Item", "revision": 7}]


@pytest.mark.parametrize("defect", ["missing", "type", "required"])
def test_projection_refusal_identifies_the_offending_field(defect):
    from maxitor_plugin_sdk.events.contract_changes import payload_problem

    source = _release("org.stock")["events"]["org.stock:RenamedEvent"]["payload"]
    target = deepcopy(source)
    assert payload_problem(target, source) is None
    if defect == "missing":
        del source["properties"]["title"]
    elif defect == "type":
        source["properties"]["title"]["type"] = "integer"
    else:
        source["required"].clear()
    assert "fields.title" in payload_problem(target, source)
