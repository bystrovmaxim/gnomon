"""One organization, actor and item per decision, independent of the examples' names."""

from datetime import UTC, datetime

import httpx
import pytest
from maxitor.core.plugins.core_keys import CoreKeysError, core_keys
from maxitor.core.plugins.plugin_tokens import PluginTokensController
from maxitor_plugin_sdk.availability import Availability, AvailabilityError, GatewayClient
from maxitor_plugin_sdk.checks import passport_problems
from maxitor_plugin_sdk.plugin_schema import parse_plugin_schema

from tests import optional_fixture as f
from tests.test_plugins_marketplace import _bound, _preview
from tests.test_presence import ORIGIN, attach, join, view


def page(world, owner, path, code="atlas"):
    return world.client.post(
        f.BASE + "pass",
        json={
            "organization": code,
            "plugin": owner,
            "kind": "frontend",
            "page": f"/{owner}{path}",
        },
    )


def link(world, owner, path, code="atlas"):
    return world.client.post(f.BASE + "member-page", json={"organization": code, "destination": f"/{owner}{path}"})


def tree(world, code="atlas"):
    response = world.client.get("/api/v1/organizations/" + code)
    assert response.status_code == 200
    return response.json()


@pytest.fixture
def restricted(monkeypatch):
    world = f.pair()
    keys = PluginTokensController(world.gateway_key)
    entries = {"atlas": {"201": "Cedar"}, "other": {"202": "Cypress"}}
    pages = []
    flags = {"fault": None}

    async def read(client, url, params, headers):
        name, _, code, _, resource = url.split("/p/")[1].split("/")
        assert resource == "items" and params["limit"] == "200"
        actor = keys.read(headers["authorization"].removeprefix("Bearer "))
        assert actor and actor["org"] == code
        assert actor["aud"] == world.plugins._plugin_by("name", name)["passport_id"]
        cursor = params.get("after")
        pages.append((code, cursor))
        if not cursor:
            return httpx.Response(200, json={"entries": [{"key": str(i)} for i in range(1, 201)], "next": "cursor"})
        assert cursor == "cursor"
        if flags["fault"] == "interrupted":
            return httpx.Response(503)
        if flags["fault"] == "incomplete":
            return httpx.Response(200, json={"entries": []})
        if flags["fault"] == "cycle":
            return httpx.Response(200, json={"entries": [], "next": cursor})
        allowed = entries[code] if "administrator" in actor["roles"] else {}
        return httpx.Response(200, json={"entries": [{"key": k, "title": v} for k, v in allowed.items()], "next": None})

    monkeypatch.setattr(httpx.AsyncClient, "get", read)
    monkeypatch.setenv("MAXITOR_GATEWAY_URL", "http://gateway")
    return world, entries, pages, flags


def test_saved_link_checks_the_live_object_even_when_the_connection_remains(restricted):
    world, entries, pages, _ = restricted
    target = "/summary/201"
    assert page(world, "board", target).is_success
    assert pages == [("atlas", None), ("atlas", "cursor")]
    assert link(world, "board", target).is_success
    assert page(world, "board", "/summary/202", "other").is_success
    for open_page in (page, link):
        foreign = open_page(world, "board", target, "other")
        missing = open_page(world, "board", "/summary/absent", "other")
        assert foreign.status_code == missing.status_code == 404
        assert foreign.json() == missing.json() == {"error": "not_found"}

    actor = world.storage.tables['"user"'][0]
    actor["is_admin"] = False
    assert page(world, "board", "/summary/1").status_code == 200
    for open_page in (page, link):
        assert open_page(world, "board", target).status_code == 404
        assert open_page(world, "board", "/detail/1").status_code == 404
    actor["is_admin"] = True
    assert link(world, "board", target).is_success
    del entries["atlas"]["201"]
    assert link(world, "board", target).status_code == page(world, "board", target).status_code == 404
    assert tree(world)["dependencies"]["board"] == ["catalog"]
    assert entries["other"] == {"202": "Cypress"}


@pytest.mark.parametrize("fault", ["interrupted", "incomplete", "cycle"])
def test_an_incomplete_list_cannot_establish_absence(restricted, fault):
    world, _, _, flags = restricted
    flags["fault"] = fault
    for open_page in (link, page):
        result = open_page(world, "board", "/summary/201")
        assert result.status_code == 502 and "Cedar" not in result.text
    assert page(world, "board", "").is_success
    flags["fault"] = None
    assert link(world, "board", "/summary/201").is_success


def sdk(world, slug, code="atlas"):
    return GatewayClient(code, f.issued(world, slug), transport=httpx.ASGITransport(app=world.client.app))


def rename(world, old, name, passport):
    world.plugins._plugin_by("name", old).update(name=name, passport_id=passport)
    for node in world.plugins.tables["plugin_node"]:
        for key in ("full_name", "parent"):
            node[key] = node[key].replace(old + ":", name + ":")


@pytest.mark.parametrize(
    "names",
    [
        ("board", "org.board", "catalog", "org.catalog"),
        ("shelf", "net.example.digest", "library", "net.example.inventory"),
    ],
)
async def test_sdk_preview_panel_tree_and_gateway_agree_for_unrelated_identities(restricted, names):
    world, _, _, _ = restricted
    consumer, cid, provider, pid = names
    rename(world, "board", consumer, cid)
    rename(world, "catalog", provider, pid)
    world.plugins.tables["plugin_optional_dependencies"][0].update(passport_id=pid, provider_name=provider)
    peer = f.selected(world, provider)
    version = world.plugins._version_of(peer["plugin_version_id"])
    user = _bound(world)
    with world.client, world.client.websocket_connect("/api/v1/organizations/atlas/presence", headers=ORIGIN) as ws:
        tab = join(world, "atlas")
        attach(ws, tab)
        view(ws, "/" + consumer, number=2)
        for reason in ("connected", "disabled", "version", "approval", "missing", "connected"):
            peer["state"] = {"disabled": "disabled", "missing": "removed"}.get(reason, "enabled")
            version.update(version="2.0.0" if reason == "version" else "1.0.0", protected=reason == "approval")
            f.advance(peer)
            expected = reason == "connected"
            result = await sdk(world, consumer).availability(pid)
            assert result == Availability(expected, {"summary": expected, "other": False})
            details = world.client.get("/api/v1/organizations/atlas/plugins/" + cid).json()
            (edge,) = details["optional_dependencies"]
            assert edge["reason"] == reason
            plan = _preview(world, user, cid).json()
            (effect,) = plan["effects"]
            assert effect["before"] == edge and effect["after"]["reason"] == "inactive"
            frame = tree(world)
            assert frame["dependencies"][consumer] == ([provider] if expected else [])
            assert [n["name"] for n in frame["tree"]].count(consumer + ":summary") == int(expected)
            destination = f"/{consumer}/summary/201"
            opened = world.client.post(
                f.BASE + "panel-open",
                json={
                    "organization": "atlas",
                    "tab": tab,
                    "tab_revision": 0,
                    "view": 2,
                    "source": "/" + consumer,
                    "destination": destination,
                },
            )
            delegated = f.exchange(
                world, f.issued(world, consumer), plugin=provider, scope=f"/p/{provider}/api/atlas/items"
            )
            assert opened.status_code == delegated.status_code == (200 if expected else 404)
            assert page(world, consumer, "").status_code == 200


async def test_api_only_and_undeclared_callers_have_the_same_nodes_but_different_rights(restricted):
    world, _, _, _ = restricted
    tables = world.plugins.tables
    tables["plugin_node"] = [
        n for n in tables["plugin_node"] if n["parent"] == "root" or not n["full_name"].startswith("board:")
    ]
    before = tree(world)["tree"]
    assert await sdk(world, "board").availability("org.catalog") == Availability(True, {})
    assert f.exchange(world, f.issued(world)).status_code == 200
    assert link(world, "board", "/summary/201").status_code == 404
    tables["plugin_optional_dependencies"].clear()
    assert tree(world)["tree"] == before
    for name in ("org.catalog", "org.absent"):
        with pytest.raises(AvailabilityError) as error:
            await sdk(world, "board").availability(name)
        assert error.value.status == 404
    assert f.exchange(world, f.issued(world)).status_code == 404
    assert page(world, "catalog", "").status_code == 200
    with world.client, world.client.websocket_connect("/api/v1/organizations/atlas/presence", headers=ORIGIN) as ws:
        tab = join(world, "atlas")
        attach(ws, tab)
        view(ws, "/board", number=1)
        refused = world.client.post(
            f.BASE + "panel-open",
            json={
                "organization": "atlas",
                "tab": tab,
                "tab_revision": 0,
                "view": 1,
                "source": "/board",
                "destination": "/catalog",
            },
        )
        assert refused.status_code == 404


@pytest.mark.parametrize("first,second", [("catalog", "board"), ("board", "catalog")])
def test_competing_confirmations_apply_one_reviewed_change(first, second):
    world = f.pair()
    reviews = []
    for name in (first, second):
        tab = _bound(world)
        body = {"code": "atlas", "passport_id": "org." + name}
        proof = _preview(world, tab, body["passport_id"]).json()["review"]
        reviews.append((tab, dict(body, review=proof)))
    for (headers, data), expected in zip(reviews, (200, 409), strict=True):
        result = world.client.post("/api/v1/plugins/disable", headers=headers, json=data)
        assert result.status_code == expected
    assert f.selected(world, first)["state"] == "disabled"
    assert f.selected(world, second)["state"] == "enabled"
    assert tree(world, "other")["dependencies"]["board"] == ["catalog"]


@pytest.mark.parametrize("name", ["board", "catalog"])
def test_restore_refreshes_only_the_changed_organization_after_commit(name, monkeypatch):
    world = f.pair()
    target = f.selected(world, name)
    target["state"] = "disabled"
    seen = []

    def refresh(organization):
        seen.append((organization, f.selected(world, name)["state"]))

    monkeypatch.setattr(world.presence, "invalidate", refresh)
    tab = _bound(world)
    body = {"code": "atlas", "passport_id": "org." + name}
    proof = _preview(world, tab, body["passport_id"], "enable").json()["review"]
    url = "/api/v1/plugins/enable"
    assert world.client.post(url, headers=_bound(world), json=dict(body, review=proof)).status_code == 409
    assert seen == []
    assert world.client.post(url, headers=tab, json=dict(body, review=proof)).status_code == 200
    assert seen == [(target["organization_id"], "enabled")]
    assert tree(world)["dependencies"]["board"] == ["catalog"]


def test_an_optional_edge_grants_neither_a_subscription_nor_a_cross_schema_key():
    edge = {"id": "org.catalog", "name": "catalog", "optional": True, "version": ">=1,<2"}
    rule = {"from": edge["id"], "receiver": "/events/item", "events": "any", "channels": "any", "levels": "any"}
    passport = {
        "passport": 6,
        "name": "board",
        "title": "Board",
        "description": "Read an item.",
        "id": "org.board",
        "version": "1.0.0",
        "sdk": 2,
        "requires": {"maxitor": ">=4.25,<5"},
        "backend": {"app": "board.app:create_app"},
        "frontend": {"source": "board/web", "navigation": "board/navigation.yaml"},
        "dependencies": [edge, {"extension": "events", "version": ">=1,<2"}],
    }
    assert not passport_problems(passport)
    assert "events" not in passport
    declared = {**passport, "events": {"receives": [rule]}}
    assert not passport_problems(declared)
    assert passport_problems({**declared, "dependencies": passport["dependencies"][1:]})
    from maxitor.core.plugins.event_registry import declaration_rows

    evidence = {"catalog": {}, "capture": False, "receivers": {rule["receiver"]: {}}}
    assert list(declaration_rows("version", passport, evidence, datetime.now(UTC))) == []
    assert [table for table, _ in declaration_rows("version", declared, evidence, datetime.now(UTC))] == [
        "plugin_event_subscriptions"
    ]
    schema = parse_plugin_schema("""schema: 1
tables:
  summary:
    description: Item reference.
    columns:
      item_id: {type: uuid, nullable: false, description: The item.}
""")
    with pytest.raises(CoreKeysError):
        core_keys(
            """foreign_keys:
  - from: {table: summary, columns: [organization_id, item_id]}
    to: {schema: catalog, table: item, columns: [organization_id, id]}
""",
            schema,
        )
