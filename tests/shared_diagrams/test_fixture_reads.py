"""Conformance of frozen reads against the two reviewed graph versions."""

import gzip
import hashlib
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).parent
ORG = "maxitor.core.domains.OrganizationDomain"
INV = "maxitor.core.entities.InvitationCoreEntity"


@pytest.fixture(scope="module")
def fixture():
    data = (ROOT / "resources/diagrams.json.gz").read_bytes()
    assert hashlib.sha256(data).hexdigest() == json.loads((ROOT / "resources/manifest.json").read_text())["sha256"]
    raw = gzip.decompress(data)
    for value in (b'"room_ticket":', b'"X-Maxitor-History-Key":', b"/private/var/folders/"):
        assert value not in raw
    return json.loads(raw)


@pytest.mark.parametrize("point", ["A", "B"])
def test_single_point(fixture, point):
    view = fixture["reads"][point]
    assert view["sidebar"][""]["level3_diagrams"]
    assert view["events"][""]
    assert view["useCases"][ORG]["roles"]
    assert view["useCases"][""]["actions"]
    assert view["entities"]["0:" + ORG]["domain_slices"]
    assert view["entities"]["1:"]["resources"]
    lifecycle = view["lifecycle"][INV + ":lifecycle:status"]
    assert ("sent", "accepted") in {(x["source"], x["target"]) for x in lifecycle["transitions"]}
    assert view["card"][INV]["label"] == "InvitationCoreEntity"


@pytest.mark.parametrize("key", ["A", "B", "AB", "BA", "AA", "BB"])
def test_all_map_chunks(fixture, key):
    view = fixture["reads"][key]
    overview = view["overview"][""]
    assert overview["state"] == "ready"
    assert "nodes" not in overview
    for area in overview["areas"]:
        for level in ("2", "3"):
            assert set(view["area"][level + ":" + area["id"]]) >= {"nodes", "edges", "across"}


@pytest.mark.parametrize("key,added,removed", [("AB", 349, 10), ("BA", 10, 349), ("AA", 0, 0), ("BB", 0, 0)])
def test_order_and_origins(fixture, key, added, removed):
    pair = fixture["reads"][key]
    result = pair["compare"][""]
    assert result["counts"]["nodes"]["added"] == added
    assert result["counts"]["nodes"]["removed"] == removed
    assert bool(pair["changes"][""]) is (key[0] != key[1])
    event = "maxitor.core.events.InvitationAcceptedEvent"
    status = pair["differences"]["node:" + event]
    assert status["status"] == ("changed" if added else "unchanged")
    assert all("before" in row for row in status["differences"] if row["change"] == "removed")
    assert all("after" in row for row in status["differences"] if row["change"] == "added")
