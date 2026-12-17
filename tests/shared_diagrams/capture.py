"""Prepare the two reviewed, private plugin snapshots from the real viewer in an isolated process."""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any
from urllib.parse import quote

from fastapi.testclient import TestClient
from reference_source import PINS, ROOT, WEB, checked_blob, compare, history

OUTPUT = Path(__file__).parent / "resources"


def anchor_index(reads: dict[str, Any]) -> dict[str, Any]:
    """Index stable semantic occurrences without exposing raw object IDs in room messages."""
    regions: dict[str, list[str]] = {}
    targets: dict[str, list[str]] = {}
    for family in ("lifecycle_fsm", "erd", "events", "events_all", "use_case", "use_case_all", "interchange_graph"):
        for region in ("main", "second"):
            scope = [family, region]
            prefix = hashlib.sha256(json.dumps(scope, separators=(",", ":")).encode()).hexdigest()[:16]
            if regions.setdefault(prefix, scope) != scope:
                raise ValueError("Ambiguous scope")
    for key in reads:
        pair = key if len(key) == 2 else key * 2
        for target, delta in reads[pair]["differences"].items():
            kind, identity = target.split(":", 1)
            origins = {"added": ("after",), "removed": ("before",)}.get(delta["status"], ("before", "after", "both"))
            for origin in origins if len(key) == 2 else ("own",):
                value = [key, kind, identity, origin]
                code = hashlib.sha256(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()[:48]
                if targets.setdefault(code, value) != value:
                    raise ValueError("Ambiguous target")
    return {"regions": regions, "targets": targets}


def capture(client: TestClient, info: dict[str, Any]) -> dict[str, Any]:
    from maxitor.web.model.diagrams.actions.compare_element_action import written_difference

    client.get("/api/history/open", params={"history": info["history"]}).raise_for_status()
    graphs = {key: json.loads(checked_blob(rev, digest)) for key, (rev, digest, _) in zip("AB", PINS, strict=True)}
    source = {key: f"{info['port']}/api/v1/history/public/versions/{info[key.lower()]}?link={quote(info['history'], safe='')}"
              for key in graphs}
    reads: dict[str, Any] = {}
    for point in ("B", "A", "AB", "BA", "AA", "BB"):
        print("Preparing", point, flush=True)
        params = {"source": source[point[-1]]}
        if len(point) == 2:
            params["a"] = source[point[0]]

        def get(path: str, context: dict[str, str] = params, **query: Any) -> Any:
            route = "/api/sidebar" if path == "sidebar" else "/api/v1/" + path
            response = client.get(route, params={**context, **query})
            response.raise_for_status()
            return response.json()

        view: dict[str, dict[str, Any]] = {}
        reads[point] = view
        for _ in range(600):
            overview = get("map/overview")
            if overview["state"] == "ready":
                break
            time.sleep(0.2)
        else:
            raise TimeoutError("Map preparation timed out")
        if any(row.get("failed") for row in overview["areas"]):
            raise ValueError("Incomplete map")
        view["overview"] = {"": overview}
        view["area"] = {f"{level}:{row['id']}": get("map/area", id=row["id"], level=level)
                        for row in overview["areas"] for level in (2, 3)}
        if len(point) == 2:
            view["compare"] = {"": get("compare")}
            view["inside"] = {"": get("compare/changed-inside")["actions"]}
            view["changes"] = {"": get("map/changes")["changes"]}
            delta = compare(graphs[point[0]], graphs[point[1]])
            view["differences"] = {
                f"{kind}:{identity}": {"status": item.status.value,
                                      "differences": [written_difference(row) for row in item.differences]}
                for kind, items in (("node", delta.nodes), ("edge", delta.edges)) for identity, item in items.items()
            }
            sample = "maxitor.core.events.InvitationAcceptedEvent"
            if view["differences"]["node:" + sample] != get("compare-element", kind="node", id=sample):
                raise ValueError("Detail capture mismatch")
            continue
        for op, path in (("sidebar", "sidebar"), ("events", "events-explorer"), ("domains", "list-domains"),
                         ("kinds", "list-entity-kinds")):
            view[op] = {"": get(path)}
        domains = [row["qualname"] for row in view["domains"][""]["list_domains"]]
        view["useCases"] = {"": get("use-case-diagram")["domain_use_case_diagram"]}
        for domain in domains:
            view["useCases"][domain] = get("domain-use-case-diagram", domain_id=domain)["domain_use_case_diagram"]
        view["entities"] = {f"{hop}:{domain}": get("list-entities", domain_qualnames=[domain] if domain else domains,
                                                    include_one_hop_neighbors=bool(hop))
                            for domain in ["", *domains] for hop in range(2)}
        view["lifecycle"] = {n["id"]: get("lifecycle-finite-automaton", lifecycle_graph_node_id=n["id"])["lifecycle_finite_automaton"]
                             for n in graphs[point]["nodes"] if n["type"] == "Lifecycle"}
        view["card"] = {n["id"]: get("element-card", id=n["id"]) for n in graphs[point]["nodes"]}
    return {"points": {k: p[2] for k, p in zip("AB", PINS, strict=True)}, "reads": reads}


def main() -> None:
    with history(ROOT / WEB) as info, tempfile.TemporaryDirectory() as scratch:
        os.environ.update(MAXITOR_PUBLIC_PORT=info["port"], MAXITOR_MAP_CACHE=scratch)
        from maxitor.web.api.app import create_app
        with TestClient(create_app()) as client:
            result = capture(client, info)
    result["anchors"] = anchor_index(result["reads"])
    raw = json.dumps(result, separators=(",", ":"), ensure_ascii=False).encode()
    if info["port"].encode() in raw or b'"room_ticket":' in raw or scratch.encode() in raw:
        raise ValueError("A transport value escaped into the fixture")
    packed = gzip.compress(raw, mtime=0)
    OUTPUT.mkdir(exist_ok=True)
    (OUTPUT / "diagrams.json.gz").write_bytes(packed)
    manifest = {"sha256": hashlib.sha256(packed).hexdigest(), "graphs": [row[1] for row in PINS],
                "reads": {key: {op: len(rows) for op, rows in data.items()} for key, data in result["reads"].items()}}
    (OUTPUT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    main()
