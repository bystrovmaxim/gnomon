"""Generate the two examples' native navigation from the sidebar shared by their snapshots."""

from __future__ import annotations

import gzip
import json
import re
from pathlib import Path
from typing import Any

import yaml

HERE = Path(__file__).resolve().parent
# Each entry gives the original diagram kind, its route and its existing tree icon.
VIEWS = {
    "graph": ("interchange_graph", "map", "graph"),
    "erd_all": ("erd", "erd", "entity-view"),
    "use_case_all": ("use_case_all", "use-cases", "use-cases"),
    "events_all": ("events_all", "events", "events"),
    "erd_domain": ("erd", "erd", "entity-view"),
    "use_case_domain": ("use_case", "use-cases", "use-cases"),
    "events_domain": ("events", "events", "events"),
    "lifecycle_state_diagram": ("lifecycle_fsm", "lifecycle", "lifecycle"),
}
SHORT = {"erd_domain": "Entity domain view", "use_case_domain": "Use case view", "events_domain": "Events view"}


def slug(label: str) -> str:
    return re.sub(r"(?<=[a-z])(?=[A-Z])", "-", label).lower()


def navigation(name: str) -> tuple[bytes, bytes]:
    reads = json.loads(gzip.decompress((HERE / "resources/diagrams.json.gz").read_bytes()))["reads"]
    first, second = (reads[point]["sidebar"][""] for point in "AB")
    if any(first[key] != second[key] for key in first.keys() | second.keys() if key != "fingerprint"):
        raise ValueError("Only a sidebar common to both snapshots may become static navigation")
    pages: dict[str, dict[str, Any]] = {}

    def leaf(row: dict[str, Any], parent: str, order: int) -> dict[str, Any]:
        kind, tail, icon = VIEWS[row["type"]]
        scope: dict[str, Any] = {"kind": kind}
        if kind == "lifecycle_fsm":
            scope.update(lifecycle_graph_node_id=row["id"], host_entity_interchange_id=row["host_id"])
            tail = slug(row["host_id"].split(".")[-1])
        if kind in ("events", "use_case"):
            scope["domain_qualifier"] = row["parent_id"]
        if kind == "erd":
            scope["qualifier"] = None if row["type"] == "erd_all" else row["parent_id"]
        path = "/" + parent + "/" + tail
        if path in pages:
            raise ValueError("Duplicated diagram page")
        pages[path] = scope
        return dict(id=parent + "." + tail, title=SHORT.get(row["type"], row["label"]), icon=icon,
                    order=order, page=path, roles=["member"])

    def branch(key: str, title: str, order: int, children: list[dict[str, Any]]) -> dict[str, Any]:
        return dict(id=key, title=title, icon="branch", order=order, roles=["member"], opens="expand", children=children)

    apps = [leaf(row, "applications", i) for i, row in enumerate(first["level2_diagrams"], 1)]
    domains = []
    for i, domain in enumerate(first["level2_nodes"], 1):
        key = slug(domain["label"])
        rows = [row for row in first["level3_diagrams"] if row["parent_id"] == domain["id"]]
        domains.append(branch(key, domain["label"], i, [leaf(row, key, n) for n, row in enumerate(rows, 1)]))
    root = dict(id="diagram_" + name, attach="root", title="Diagrams " + name.upper(), icon="graph",
                order={"a": 520, "b": 530}[name], page="/", roles=["member"], opens="enter",
                children=[branch("applications", "Applications", 1, apps), branch("domains", "Domains", 2, domains)])
    document = yaml.safe_dump({"navigation": 4, "nodes": [root]}, sort_keys=False, allow_unicode=True)
    return document.encode(), (json.dumps(pages, indent=2) + "\n").encode()
