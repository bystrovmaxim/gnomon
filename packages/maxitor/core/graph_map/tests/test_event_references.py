"""An installation overlays matching public offers on the immutable graph."""

from copy import deepcopy

from maxitor.graph_map.assemble import resolve_event_references


def test_resolve_ordinary_references_keeps_journal_and_future_filter():
    nodes = [
        {"id": "action", "type": "Action", "label": "Receive"},
        {
            "id": "any",
            "type": "EventReference",
            "label": "notes:any",
            "properties": {"writer": "notes", "event": "any"},
        },
        {
            "id": "journal",
            "type": "EventReference",
            "label": "journal:organization",
            "properties": {"scope": "organization"},
        },
    ]
    edge = {
        "id": "link",
        "source_id": "action",
        "target_id": "any",
        "type": "subscribes",
        "relationship": "Association",
        "is_dag": False,
        "properties": {"selectors": [{"channels": ["security"], "levels": ["info"]}]},
    }
    journal = {**edge, "id": "protected", "target_id": "journal", "properties": {"scope": "organization"}}
    document = {"nodes": nodes, "edges": [edge, journal]}
    before = deepcopy(document)
    assert resolve_event_references(document, {}) == before
    result = resolve_event_references(
        document,
        {"notes": [("Login", "security", "info"), ("Secret", "security", "warning"), ("Ignored", "business", "info")]},
    )
    assert result["nodes"][-1]["id"] == "event:notes:Login"
    assert [x["target_id"] for x in result["edges"]] == ["any", "journal", "event:notes:Login"]
    assert result["edges"][1] == journal
    assert document == before
    assert resolve_event_references(result, {"notes": [("Login", "security", "info")]}) == result
