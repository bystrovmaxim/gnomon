"""The selected overlay survives DuckDB projection without modifying the portable graph."""

import json
from copy import deepcopy

from maxitor.web.model.diagrams.actions.list_node_types_action import interchange_node_type_from_duck
from maxitor.web.model.diagrams.resources.duckdb_graph_storage import DuckDBGraphStorage


def test_display_only_subscriptions_and_protected_reference():
    refs = [
        {
            "id": "any",
            "label": "notes:any",
            "type": "EventReference",
            "properties": {"writer": "notes", "event": "any"},
        },
        {"id": "journal", "label": "Journal", "type": "EventReference", "properties": {"scope": "organization"}},
    ]
    edge = {
        "id": "e",
        "source_id": "receive",
        "target_id": "any",
        "relationship": "Association",
        "is_dag": False,
        "type": "subscribes",
        "properties": {"selectors": [{"channels": "any", "levels": ["info"]}]},
    }
    original = {
        "nodes": refs,
        "edges": [edge, {**edge, "id": "j", "target_id": "journal", "properties": {"scope": "organization"}}],
    }
    before = deepcopy(original)
    offers = {"notes": [("Edit", "business", "info"), ("Edit", "debug", "info"), ("Hidden", "business", "critical")]}
    con = DuckDBGraphStorage.build_from_json(original, offers=offers).connection
    try:
        assert interchange_node_type_from_duck("event_reference") == "EventReference"
        assert {r[0] for r in con.execute("SELECT id FROM nodes").fetchall()} == {"journal", "any", "event:notes:Edit"}
        visible = dict(con.execute("SELECT target_id,payload FROM edges WHERE type='subscribes_edges'").fetchall())
        assert json.loads(visible["journal"]) == {"scope": "organization"}
        assert len(json.loads(visible["event:notes:Edit"])["selectors"]) == 2
        assert original == before
    finally:
        con.close()
