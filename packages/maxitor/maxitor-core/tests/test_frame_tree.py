# packages/maxitor/maxitor-core/tests/test_frame_tree.py
"""
The frame's tree and "now" over HTTP (spec 077, FR-007 – FR-013, FR-020): an organization's tree holds the core's
Settings for its administrator and the enabled plugins' nodes with their scope; installing or enabling a plugin
whose nodes would not hold is refused with the reason navigation; the watermark answers a member only.
"""

from __future__ import annotations

from typing import Any

import pytest

from tests.fakes import World

CODE = "severny-veter"
NOTES, REVIEWS = "run.aoa.maxitor.notes", "run.aoa.maxitor.reviews"

ITEM = {
    "full_name": "notes:item",
    "parent": "notes:notes",
    "node_order": 0,
    "title": None,
    "icon": None,
    "page": None,
    "each_source": "list_items",
    "each_key": "item_id",
    "roles": ["member"],
}
ITEM_NOTES = {
    "full_name": "notes:item-notes",
    "parent": "notes:item",
    "node_order": 100,
    "title": "Notes",
    "icon": "note",
    "page": "/items/{item_id}",
    "each_source": None,
    "each_key": None,
    "roles": ["member"],
}
ROOT = {
    "full_name": "notes:notes",
    "parent": "root",
    "node_order": 500,
    "title": "Notes",
    "icon": "note",
    "page": "/",
    "each_source": None,
    "each_key": None,
    "roles": ["member"],
}


def _reviews(parent: str) -> dict[str, Any]:
    return {
        "full_name": "reviews:reviews",
        "parent": parent,
        "node_order": 0,
        "title": "Reviews",
        "icon": None,
        "page": "/items/{item_id}/reviews",
        "each_source": None,
        "each_key": None,
        "roles": [],
    }


@pytest.fixture
def world() -> World:
    w = World()
    w.signed(w.sign_up())
    assert w.client.post("/api/v1/organizations", json={"name": "Severny Veter", "code": CODE}).status_code == 200
    w.plugins.offer(NOTES, "notes", "Notes", nodes=(ROOT, ITEM, ITEM_NOTES))
    return w


def _org_id(world: World) -> str:
    return str(next(o["id"] for o in world.storage.tables["organization"] if o["code"] == CODE))


def _act(world: World, passport_id: str, verb: str) -> tuple[int, dict[str, Any]]:
    answer = world.client.post(f"/api/v1/plugins/{verb}", json={"code": CODE, "passport_id": passport_id})
    return answer.status_code, dict(answer.json())


def _tree(world: World) -> dict[str, dict[str, Any]]:
    return {node["name"]: node for node in world.client.get(f"/api/v1/organizations/{CODE}").json()["tree"]}


def test_an_administrator_sees_settings_and_the_enabled_plugins_nodes_with_their_scope(world: World) -> None:
    assert set(_tree(world)) == {"core:settings", "core:settings.organization", "core:settings.users", "core:settings.plugins"}
    assert _act(world, NOTES, "install") == (200, {"state": "installing"})
    world.plugins.set_state(_org_id(world), NOTES, "enabled")
    tree = _tree(world)
    assert tree["core:settings.plugins"]["page"] == "/settings/plugins"
    assert tree["notes:item"]["each"] == {"source": "list_items", "key": "item_id"}
    assert tree["notes:item-notes"]["scope"] == ["item_id"]
    assert "controls" not in tree["notes:item-notes"]


def test_a_plugin_attached_to_a_plugin_it_does_not_depend_on_is_refused(world: World) -> None:
    world.plugins.offer(REVIEWS, "reviews", "Reviews", nodes=(_reviews("notes:item"),))
    assert _act(world, NOTES, "install") == (200, {"state": "installing"})
    world.plugins.set_state(_org_id(world), NOTES, "enabled")
    status, body = _act(world, REVIEWS, "install")
    assert status == 409 and body["error"] == "navigation" and "direct dependency" in body["detail"]
    refused = [var for _m, var in world.logger.lines if type(var).__name__ == "InstallRefusedEvent"]
    assert [e.reason for e in refused] == ["navigation"]


def test_a_dependency_gives_its_node_and_its_scope(world: World) -> None:
    world.plugins.offer(REVIEWS, "reviews", "Reviews", needs=(NOTES,), nodes=(_reviews("notes:item"),))
    for passport_id in (NOTES, REVIEWS):
        assert _act(world, passport_id, "install") == (200, {"state": "installing"})
        world.plugins.set_state(_org_id(world), passport_id, "enabled")
    tree = _tree(world)
    assert tree["reviews:reviews"]["parent"] == "notes:item" and tree["reviews:reviews"]["scope"] == ["item_id"]
    opened = world.client.get(f"/api/v1/organizations/{CODE}").json()
    assert opened["owners"] == ["notes", "reviews"]
    assert opened["dependencies"] == {"notes": [], "reviews": ["notes"]}


def test_enabling_a_plugin_whose_nodes_would_not_hold_is_refused(world: World) -> None:
    world.plugins.offer(REVIEWS, "reviews", "Reviews", needs=(NOTES,), nodes=(_reviews("notes:folder"),))
    assert _act(world, NOTES, "install") == (200, {"state": "installing"})
    world.plugins.set_state(_org_id(world), NOTES, "enabled")
    status, body = _act(world, REVIEWS, "install")
    assert status == 409 and body["error"] == "navigation" and "does not exist" in body["detail"]


def test_the_watermark_answers_a_member_and_no_one_else(world: World) -> None:
    answer = world.client.get(f"/api/v1/organizations/{CODE}/watermark")
    assert answer.status_code == 200
    at = answer.json()["at"]
    assert at is not None and at.endswith("Z") and len(at.split(".")[1]) == 7
    assert world.client.get("/api/v1/organizations/made-up/watermark").status_code == 404


def _read_tree(w, code="atlas"):
    reply = w.client.get("/api/v1/organizations/" + code)
    assert reply.status_code == 200, reply.text
    return reply.json()


@pytest.mark.parametrize("reverse", [True, False])
def test_optional_branch_is_restored_once_and_never_crosses_organizations(reverse):
    from tests import optional_fixture as f

    w = f.pair(reverse)

    first, second = ("board", "catalog") if reverse else ("catalog", "board")
    f.selected(w, second)["state"] = "disabled"
    assert [n["name"] for n in _read_tree(w)["tree"] if n["owner"] == second] == []
    assert f.issued(w, first)
    assert w.client.post(
        f.BASE + "pass", json={"organization": "atlas", "plugin": first, "kind": "frontend", "page": "/" + first}
    ).is_success
    f.selected(w, second)["state"] = "enabled"
    f.advance(f.selected(w, second))
    for state in ("enabled", "disabled", "enabled"):
        f.selected(w, "catalog")["state"] = state
        f.advance(f.selected(w, "catalog"))
        view = _read_tree(w)
        assert view["dependencies"]["board"] == (["catalog"] if state == "enabled" else [])
        assert _read_tree(w, "other")["dependencies"]["board"] == ["catalog"]
        nodes = [n for n in view["tree"] if n["owner"] == "board"]
        assert [n["name"] for n in nodes] == (
            ["board:home", "board:summary", "board:detail"] if state == "enabled" else ["board:home"]
        )
        if state == "enabled":
            assert nodes[1]["scope"] == ["item_id"] and nodes[1]["opens"] == "enter"


def test_a_changed_attachment_key_hides_the_page_until_the_provider_restores_it():
    from tests import optional_fixture as f

    w = f.pair()
    w.storage.tables['"user"'][0]["is_admin"] = False
    assert "board:detail" not in [n["name"] for n in _read_tree(w)["tree"]]
    next(n for n in w.plugins.tables["plugin_node"] if n["full_name"] == "catalog:items")["each_key"] = "different"
    assert _read_tree(w)["dependencies"]["board"] == ["catalog"]
    assert "board:summary" not in [n["name"] for n in _read_tree(w)["tree"]]
    assert f.exchange(w, f.issued(w)).is_success
    page = {"organization": "atlas", "destination": "/board/summary/7"}
    assert w.client.post(f.BASE + "member-page", json=page).status_code == 404
    next(n for n in w.plugins.tables["plugin_node"] if n["full_name"] == "catalog:items")["each_key"] = "item_id"
    assert [n["name"] for n in _read_tree(w)["tree"]].count("board:summary") == 1


def test_panel_opens_require_the_exact_live_tab_and_current_list_while_direct_links_do_not(monkeypatch):
    import httpx

    from tests import optional_fixture as f
    from tests.test_presence import ORIGIN, attach, join, view

    w = f.pair()
    changed = False
    outage = False
    seen = []
    queries = []
    fetch = w.plugins._fetch

    async def counted(query, params=None):
        if "plugin_optional_dependencies" in query:
            queries.append(query)
        return await fetch(query, params)

    monkeypatch.setattr(w.plugins, "_fetch", counted)

    async def read(client, url, params, headers):
        seen.append(params.get("after"))
        if outage:
            return httpx.Response(503)
        if changed:
            channel = next(iter(w.presence.channels.values()))
            channel.view += 1
        if "after" not in params:
            return httpx.Response(200, json={"entries": [{"key": "7"}], "next": "second"})
        return httpx.Response(200, json={"entries": [{"key": "8"}], "next": None})

    monkeypatch.setattr(httpx.AsyncClient, "get", read)
    base = dict(kind="frontend", plugin="board", organization="atlas")

    def direct(page):
        return w.client.post(f.BASE + "pass", json=dict(base, page=page))

    with w.client:
        tab = join(w, "atlas")
        with w.client.websocket_connect("/api/v1/organizations/atlas/presence", headers=ORIGIN) as socket:
            attach(socket, tab)
            view(socket, "/board", number=3)
            data = dict(
                organization="atlas", tab=tab, tab_revision=0, view=3, source="/board", destination="/board/summary/8"
            )

            def check(**changes):
                return w.client.post(f.BASE + "panel-open", json={**data, **changes})

            assert check().status_code == 200
            assert check(source="/catalog").status_code == 404
            assert check(view=2).status_code in (404, 409)
            assert check(tab=join(w, "atlas")).status_code in (404, 409)
            current = w.presence.tabs[tab]
            foreign = w.presence.issue(current.organization, current.account, "different-session")
            assert check(tab=foreign).status_code == 404
            assert check(destination="/catalog").status_code == 200
            assert check(destination="/board/summary/9").status_code == 404
            queries.clear()
            assert direct("/board/summary/7").is_success
            first = len(queries)
            queries.clear()
            assert direct("/board/summary/8").is_success
            assert first == len(queries) > 0  # More list pages cannot add dependency queries.
            outage = True
            assert check().status_code == 502
            assert (
                w.client.post(
                    f.BASE + "member-page", json={"organization": "atlas", "destination": data["destination"]}
                ).status_code
                == 502
            )
            outage = False
            assert direct("/board/summary/9").status_code == 404
            assert "second" in seen
            changed = True
            assert check().status_code in (404, 409)
            changed = False
            view(socket, "/catalog", number=7)
            assert check(view=7, source="/catalog", destination="/board").status_code == 404
            assert direct("/board").is_success
