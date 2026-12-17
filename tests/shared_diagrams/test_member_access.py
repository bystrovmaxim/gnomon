"""All five reads have the same authenticated member boundary."""

import pytest

A = "2026-12-15T12:33:38.000000Z"
B = "2026-12-17T10:28:04.000000Z"
INV = "maxitor.core.entities.InvitationCoreEntity"
BASE = {"family": "lifecycle_fsm"}
HISTORY = {"from_at": "2026-12-01T00:00:00.000000Z", "to_at": B}
ROW = {**BASE, "op": "lifecycle", "key": INV + ":lifecycle:status"}
CARD = {**BASE, "op": "card", "key": INV}
ROUTES = [
    ("history/list_diagram_milestones", HISTORY), ("diagram", ROW), ("detail", CARD),
    ("follow-contract", {}), ("follow-anchor", {"page": "/", "anchor": "unknown"}),
]


@pytest.mark.parametrize("path,params", ROUTES)
def test_authentication(plugin, path, params):
    get, _, _, name = plugin
    for roles in [["member"], ["member", "administrator"], ["member", "plugin-installer"]]:
        response = get(path, params, claims={"roles": roles})
        assert response.status_code == 200, response.text[:180]
        assert "no-store" in response.headers["cache-control"]
    other = "b" if name == "a" else "a"
    for bad in [
        {"claims": {"roles": []}}, {"claims": {"roles": ["service", "plugin-installer"]}},
        {"claims": {"roles": ["former-member"]}}, {"claims": {"org": "other"}},
        {"claims": {"aud": "io.github.bystrovmaxim.diagram-" + other}}, {"claims": {"iss": "other"}},
        {"claims": {"exp": 0}}, {"without": "exp"}, {"without": "sid"}, {"invalid": True}, {"algorithm": "HS256"}, {"signed": False},
    ]:
        denied = get(path, params, **bad)
        assert denied.status_code in (401, 403), (bad, denied.text[:120])
        assert INV not in denied.text and A not in denied.text and B not in denied.text


def test_exact_moments_and_denial(plugin):
    get, grants, _, _ = plugin
    for when, expected in [(None, "B"), (B, "B"), (A, "A"), ("2026-12-17T10:28:03.999999Z", "A")]:
        params = {**ROW, "at": when} if when else ROW
        assert get("diagram", params).json()["revisions"] == expected
    assert get("diagram", {**ROW, "at": HISTORY["from_at"]}).status_code == 404
    assert get("diagram", {**ROW, "at": "2026-02-31T00:00:00.000000Z"}).status_code == 422
    assert get("diagram", {**ROW, "op": "area"}).status_code == 422
    assert get("detail", {**CARD, "key": "../secret"}).status_code == 404
    grants.remove("B")
    milestones = get(ROUTES[0][0], HISTORY).json()["milestones"]
    assert [p["at"] for p in milestones] == [A]
    assert get("diagram", {**ROW, "at": A}).status_code == 200
    for path, query in [("diagram", ROW), ("detail", CARD)]:
        for selection in ({}, {"at": B}, {"mode": "diff", "at": A, "against": B},
                          {"mode": "split", "at": A, "against": B, "side": "a"}):
            denied = get(path, {**query, **selection})
            assert denied.status_code == 403
            assert INV not in denied.text
    grants.clear()
    assert get("diagram", {**ROW, "at": A}).status_code == 403
