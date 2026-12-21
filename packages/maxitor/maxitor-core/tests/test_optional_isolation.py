"""One organization, actor and item per decision, independent of the examples' names."""

import httpx
import pytest
from maxitor.core.plugins.plugin_tokens import PluginTokensController
from maxitor_plugin_sdk.availability import Availability, AvailabilityError, GatewayClient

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


@pytest.mark.parametrize("departing", ["board", "catalog"])
def test_object_link_cannot_resolve_a_reused_item_after_reinstallation(restricted, departing):
    """Both the page and the ancestor that supplied its item belong to the saved link."""
    from uuid import uuid4

    world, entries, pages, _ = restricted
    original = f.selected(world, departing)
    saved = {departing: original["id"]}
    path = "/board/summary/201"
    routes = (
        ("member-page", {"destination": path}),
        ("pass", {"plugin": "board", "kind": "frontend", "page": path}),
    )

    def visit(endpoint, route, **bindings):
        return world.client.post(f.BASE + endpoint, json={"organization": "atlas", **route, **bindings})

    assert link(world, "board", "/summary/201").is_success
    assert page(world, "board", "/summary/201").is_success
    other = tree(world, "other")
    for state in ("disabled", "removing", "removed"):
        original["state"] = state
        assert departing not in tree(world)["owners"]
        assert not any(n["name"] == "board:summary" for n in tree(world)["tree"])
        for endpoint, route in routes:
            assert visit(endpoint, route).status_code == 404
        assert tree(world, "other") == other
        assert page(world, "board", "/summary/202", "other").is_success

    # Keep the original row, process, release, address and business key.
    replacement = dict(original, id=str(uuid4()), state="enabled")
    world.plugins.tables["organization_plugin"].append(replacement)
    entries["atlas"]["201"] = "Replacement"
    current = {departing: replacement["id"]}
    assert page(world, departing, "").is_success
    assert link(world, departing, "").is_success
    assert any(n["owner"] == departing and n["installation_id"] == replacement["id"] for n in tree(world)["tree"])
    for endpoint, route in routes:
        before = list(pages)
        for previous in ({}, {"installations": saved}, {"installations": {"board" if departing == "catalog" else "catalog": replacement["id"]}}):
            denied = visit(endpoint, route, **previous)
            assert denied.status_code == 404 and denied.json() == {"error": "not_found"}
        assert pages == before
        assert visit(endpoint, route, installations=current).is_success
    assert tree(world, "other") == other

    from tests.test_follow import report

    with world.client, world.client.websocket_connect("/api/v1/organizations/atlas/presence", headers=ORIGIN) as ws:
        binding = join(world, "atlas")
        attach(ws, binding)
        assert not report(ws, path, f"_installation_{departing}={original['id']}")["readable"]
        query = f"_installation_{departing}={replacement['id']}"
        assert report(ws, path, query + "&_private=ignored", view=2)["readable"]
        assert world.presence.tabs[binding].query == query


def test_previously_issued_direct_tab_and_service_credentials_never_follow_the_passport(restricted):
    from uuid import uuid4

    from tests.reference_gateway_fixture import service
    from tests.test_plugin_availability import ask

    world, _, _, _ = restricted
    tab = join(world, f.ORG)
    row = f.selected(world, "board")
    api = {"plugin": "board", "organization": "atlas", "kind": "backend", "tab": tab, "tab_revision": 0}
    original = f.issued(world, tab=tab, tab_revision=0)
    backend = service(world)
    delegated = f.exchange(world, original).json()["token"]
    other = world.client.post(f.BASE + "pass", json={**api, "organization": "other", "tab": None}).json()["token"]

    def write(token, audience="org.board"):
        return world.client.post("/api/v1/presence/plugin-write", json={
            "token": token, "organization": "atlas", "audience": audience,
        })

    assert write(original).is_success and write(delegated, "org.catalog").is_success
    for state in ("disabled", "removing", "removed", "reinstalled"):
        if state == "reinstalled":
            fresh = dict(row, state="enabled", id=str(uuid4()))
            world.plugins.tables["organization_plugin"].append(fresh)
        else:
            row["state"] = state
        assert not write(original).is_success
        assert not write(delegated, "org.catalog").is_success
        assert world.client.post(f.BASE + "pass", json=api).status_code == 404
        assert not f.replay(world, delegated).is_success
        for stale in (original, backend):
            assert not ask(world, stale).is_success
            assert not f.exchange(world, stale).is_success
        assert ask(world, other, organization="other").json()["available"]
        assert page(world, "catalog", "").is_success
    current = f.issued(world, tab=tab, tab_revision=0, installations={"board": fresh["id"]})
    assert write(current).is_success and ask(world, service(world)).is_success


async def test_delivery_binds_recipient_and_ends_the_original_queue_during_removal():
    from datetime import UTC, datetime, timedelta
    from hashlib import sha256
    from importlib.metadata import version
    from uuid import uuid4

    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from maxitor.core.actions.delivery_token_action import DeliveryTokenAction, DeliveryTokenParams
    from maxitor.core.event_writer_auth import EventWriter
    from maxitor.core.extension_api.delivery import TargetParams
    from maxitor.core.extensions.event_intake import INTAKE, EventIntakeController
    from maxitor.core.plugins.plugin_tokens import PLUGIN_TOKENS_CONNECTION_KEY
    from maxitor.core.plugins.storage.plugins_storage import PLUGINS_CONNECTION_KEY, PluginsStorage
    from maxitor.core.roles import EventWriterRole
    from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID
    from maxitor_plugin_sdk.installation_authority import InstallationAuthority

    from aoa.action_machine.context import Context
    from aoa.action_machine.graph.node_graph_coordinator_factory import create_node_graph_coordinator
    from aoa.action_machine.runtime.action_product_machine import ActionProductMachine
    from tests.recording_database import recording_pool

    org, release, grant = uuid4(), uuid4(), uuid4()
    installation = uuid4()
    since = datetime(2026, 1, 1, tzinfo=UTC)
    generation, digest = "a" * 32, "b" * 64
    signer = PluginTokensController(Ed25519PrivateKey.generate())
    intake = EventIntakeController({"worker": digest})
    machine = ActionProductMachine(graph_coordinator=create_node_graph_coordinator())
    target = TargetParams(
        organization=org, subscriber=JOURNAL_ID, since=since, grant=grant, writer="core", event="Added",
        channel="business", level="info", kind="journal", written_at=since,
    )
    caller = Context(user=EventWriter(
        user_id="core", roles=(EventWriterRole,), release=version("maxitor"), process="worker",
        credential_tag=sha256(digest.encode()).hexdigest(),
    ))
    live = [dict(
        organization_id=str(org), code="atlas", id=installation, plugin_id=str(uuid4()), passport_id=JOURNAL_ID,
        release=str(release), since=since, subscriber=False, optional=False, required_since=None,
        grant_id=uuid4(), generation=grant, started_at=since,
    )]

    def answer(sql, args):
        if "FROM event_service_keys" in sql:
            return dict(id=uuid4(), process_name="worker", key_hash=digest, revoked_at=None)
        if "FROM organization WHERE" in sql:
            assert args == (str(org),)
            return dict(id=str(org), code="atlas")
        if "WITH RECURSIVE periods" in sql:
            assert args == (org, "core", JOURNAL_ID)
            return live
        if "JOIN plugin_process" in sql:
            assert args == (org, str(release))
            return dict(id=str(uuid4()), address="http://127.0.0.1:8801", owner="owner",
                        name="event_log", passport_id=JOURNAL_ID)
        if "FROM plugin_event_periods" in sql:
            return []
        raise AssertionError(sql)

    pool, _ = recording_pool(answer)
    store = PluginsStorage(pool=pool)

    async def resolve(message):
        await store.open()
        try:
            return await machine.run(
                caller, DeliveryTokenAction(), DeliveryTokenParams(generation=generation, target=message),
                {INTAKE: intake, PLUGINS_CONNECTION_KEY: store, PLUGIN_TOKENS_CONNECTION_KEY: signer},
            )
        finally:
            await store.close()

    with intake.connected(resolve, generation=generation, recheck=lambda: None):
        result = await resolve(target)
        assert result.status == "ready" and result.token
        claims = signer.read(result.token)
        assert claims["generation"] == generation and claims["grant"] == str(grant)
        assert InstallationAuthority.from_claims(claims) == InstallationAuthority(
            organization_id=org, installation_id=installation, release=release, enabled_since=since,
        )
        old = live.pop()
        for state in ("removing", "reinstalled"):
            if state == "reinstalled":
                # Keep the release and grant unchanged to isolate the original subscriber period.
                live.append(dict(old, id=uuid4(), since=since + timedelta(seconds=1)))
            for settlement in (False, True):
                ended = await resolve(target.model_copy(update={"settlement": settlement}))
                assert ended.status == "ended" and not ended.token
