"""Serve the two checked-in historical graphs to a production viewer on loopback."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from maxitor.graph_builder.schemas import check_graph
from maxitor.graph_compare import compare

ROOT = Path(__file__).resolve().parents[2]
WEB = Path("packages/maxitor/maxitor-web")
BASE = "fa21a9d12b94da10728a43197df5d06fb941beff"
PINS = (
    (
        "ed08652af9b75876c76ade18638f2253a3070126",
        "ffea872f59a6898a77c981b78c996eed5eeb41d5f9694c4b793922ee51977689",
        "2026-12-15T12:33:38.000000Z",
    ),
    (
        "a438beaa427d452da370222c35a4da4901ad451b",
        "cffe71915d9550c1d742349ae2ae95bd83f1ec5016de98c706357988a5aa5e77",
        "2026-12-17T10:28:04.000000Z",
    ),
)


def checked_blob(revision: str, digest: str) -> bytes:
    data = subprocess.check_output(["git", "show", f"{revision}:{WEB}/graph.json"], cwd=ROOT)
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"Graph digest mismatch for {revision}")
    check_graph(json.loads(data))
    return data


def invitation_evidence(graphs: dict[str, bytes]) -> dict[str, Any]:
    """Check the real pair and change only a label in a separate, in-memory comparison."""
    a, b = [json.loads(graphs[rev]) for rev, _, _ in PINS]
    changes = compare(a, b)
    event = "maxitor.core.events.InvitationAcceptedEvent"
    fields = sorted(
        k.split(":")[-1]
        for k, v in changes.nodes.items()
        if k.startswith(event + ":") and v.status.value == "unchanged"
    )
    properties = [
        d.path[1] for d in changes.nodes[event].differences if d.change.value == "added" and d.path[0] == "properties"
    ]
    if (
        changes.nodes[event].status.value != "changed"
        or fields != ["account_id", "invitation_id", "is_admin", "organization_id", "user_id"]
        or sorted(properties) != ["organization", "pairs", "payload", "qualified_name"]
    ):
        raise ValueError("Unexpected invitation event comparison")
    entity = "maxitor.core.entities.InvitationCoreEntity"
    ports = ["accepted_user", "decided_by", "invited_by"]
    for graph in (a, b):
        keys = sorted(
            e["id"].split("|")[-1]
            for e in graph["edges"]
            if e["type"] == "entity_relation"
            and e["source_id"] == entity
            and e["target_id"] == "maxitor.core.entities.UserCoreEntity"
        )
        if keys != ports:
            raise ValueError("Unexpected invitation endpoints")
    renamed = json.loads(graphs[PINS[1][0]])
    next(n for n in renamed["nodes"] if n["id"] == entity)["label"] = "Renamed invitation"
    delta = compare(b, renamed)
    if (
        delta.nodes[entity].status.value != "changed"
        or delta.node_counts.changed != 1
        or (delta.node_counts.added or delta.node_counts.removed)
    ):
        raise ValueError("A retained ID must be a rename")
    return {
        "ports": ports,
        "unchanged_fields": fields,
        "added_properties": properties,
        "renamed": entity,
        "status": delta.nodes[entity].status.value,
    }


@contextmanager
def history(web: Path) -> Iterator[dict[str, Any]]:
    """The public link uses the normal test port. No private key enters a URL or trace."""
    sys.path.insert(0, str(web / "tests"))
    try:
        from fixtures.stand_in_port import PUBLIC_LINK, stand_in_port, version
    finally:
        sys.path.pop(0)
    graphs = {rev: checked_blob(rev, digest) for rev, digest, _ in PINS}
    facts = invitation_evidence(graphs)
    with stand_in_port() as port:
        port.public.versions = [
            dict(version(i, graphs[rev]), sha=rev, date=date) for i, (rev, _, date) in enumerate(PINS, 1)
        ]
        port.public.graphs = graphs
        yield {"port": port.base, "history": PUBLIC_LINK, "a": PINS[0][0], "b": PINS[1][0], "facts": facts}
