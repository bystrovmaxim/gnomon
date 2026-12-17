"""The leader and each recipient must pass the very same record and pair checks."""

import gzip
import hashlib
import json
from pathlib import Path

import pytest

DATA = json.loads(gzip.decompress((Path(__file__).parent / "resources/diagrams.json.gz").read_bytes()))
A, B = (DATA["points"][name] for name in "AB")


def digest(values):
    return hashlib.sha256(json.dumps(values, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def token(key, identity, origin):
    return "d:" + digest(["interchange_graph", "main"])[:16] + ":" + digest([key, "node", identity, origin])[:48]


@pytest.mark.parametrize("pair", ["AB", "BA"])
def test_follow_requires_both_origins_on_every_probe(plugin, pair):
    get, grants, _, _ = plugin
    assert get("follow-contract").json() == {"version": 1}
    changes = DATA["reads"][pair]["differences"]
    before, after = pair

    def target(change):
        return next(k[5:] for k, row in changes.items() if k.startswith("node:") and row["status"] == change
                    and (change != "changed" or DATA["reads"][before]["card"][k[5:]] != DATA["reads"][after]["card"][k[5:]]))

    def probe(key, at, expected, page="/"):
        value = get("follow-anchor", {"page": page, "anchor": key, "at": at})
        assert value.json() == {"readable": expected}

    changed = target("changed")
    added, removed = target("added"), target("removed")
    keys = [token(pair, changed, origin) for origin in ("before", "after", "both")]
    keys += [token(pair, added, "after"), token(pair, removed, "before")]
    assert len(set(keys)) == len(keys)
    for invalid in (changed, token(pair, removed, "after"), token(pair, added, "before"), "d:" + "0" * 64):
        probe(invalid, A, False)
    probe(keys[0], A, False, "/other")
    probe(keys[0], A, False, "/organization-domain/erd")
    probe(keys[0], A, True, "/applications/map")
    for side, revision in zip("ab", pair, strict=True):
        query = {"mode": "diff", "at": DATA["points"][after], "against": DATA["points"][before],
                 "family": "interchange_graph", "side": side, "key": changed, "op": "card"}
        assert get("detail", query).json()["value"] == DATA["reads"][revision]["card"][changed]
    for allowed in ["AB", "A", "B", "", "AB"]:
        grants.clear()
        grants.update(allowed)
        for at in [A, B]:
            for key in keys:
                probe(key, at, allowed == "AB")
        assert get("detail", query).status_code == (200 if allowed == "AB" else 403)
        probe(token("A", changed, "own"), A, "A" in allowed)
        probe(token("A", changed, "own"), B, False)
