"""Project one exported graph into the evidence that travels inside its writer's wheel."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from copy import deepcopy
from typing import Any

type Document = dict[str, Any]


def canonical(value: object) -> bytes:
    """Hash and ship the same UTF-8 representation, independent of indentation or object key order."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def project(graph: Mapping[str, Any], version: str) -> dict[str, Any]:
    """Select the organization catalog, public offers and actual receiver bindings from a 2.1 graph."""
    if graph["schema_version"] != "2.1":
        raise ValueError("event evidence requires a 2.1 graph")
    source = graph["event_source"]
    catalog = {}
    receivers: dict[str, Any] = {}
    actions = {}
    references = {}
    for node in graph["nodes"]:
        props = node["properties"]
        if node["type"] == "Event" and props["organization"] is not None:
            catalog[props["qualified_name"]] = props
        elif node["type"] == "EventReference":
            references[node["id"]] = props
        elif node["type"] == "Action" and "receiver" in props:
            receiver = props["receiver"]
            path = receiver["path"]
            actions[node["id"]] = path
            receivers[path] = {**receiver, "action": node["id"], "subscriptions": []}
    for edge in graph["edges"]:
        if edge["type"] == "subscribes":
            reference = references[edge["target_id"]]
            receiver = receivers[actions[edge["source_id"]]]
            for selector in edge["properties"].get("selectors", [{}]):
                receiver["subscriptions"].append({**reference, **selector})
    # Release evidence must survive edits to the graph used to prepare the next version.
    return deepcopy({
        "producer": source["writer"],
        "version": version,
        "graph_version": graph["schema_version"],
        "graph_sha256": hashlib.sha256(canonical(graph)).hexdigest(),
        "capture": source["capture"],
        "catalog": catalog,
        "events": {key: value for key, value in catalog.items() if value["pairs"]},
        "receivers": receivers,
    })
