# packages/maxitor/maxitor-core/tests/test_plugins_marketplace.py
"""The operator fills the marketplace: a public version waits in draft under a plugin of no owner; only PyPI or a
wheel kept in the store is taken."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

import pytest
from maxitor.core.plugins.actions.add_marketplace_version_action import AddMarketplaceVersionAction, AddVersionParams
from maxitor.core.plugins.installer_role import InstallerRole
from maxitor.core.plugins.storage.deploy_storage import DEPLOY_CONNECTION_KEY, DeployStorage

from aoa.action_machine.context.context import Context
from aoa.action_machine.context.user_info import UserInfo
from aoa.action_machine.graph.node_graph_coordinator_factory import create_node_graph_coordinator
from aoa.action_machine.runtime.action_product_machine import ActionProductMachine
from tests import test_plugins_page
from tests.recording_database import recording_pool
from tests.test_plugins_page import NOTES, act, org_id, page

world = test_plugins_page.world

SHA = "a" * 64
INSTALLER = Context(user=UserInfo(user_id="plugin-installer", roles=(InstallerRole,)))


async def _run(purl: str) -> tuple[Any, list[tuple[str, tuple[Any, ...]]]]:
    pool, connection = recording_pool(lambda q, p: None)
    storage = DeployStorage(pool=pool)
    await storage.open()
    machine = ActionProductMachine(graph_coordinator=create_node_graph_coordinator())
    try:
        result = await machine.run(
            INSTALLER,
            AddMarketplaceVersionAction(),
            AddVersionParams(purl=purl, sha256=SHA),
            {DEPLOY_CONNECTION_KEY: storage},
        )
    finally:
        await storage.close()
    return result, connection.statements


async def test_a_public_version_waits_under_a_plugin_of_no_owner() -> None:
    result, statements = await _run("pkg:pypi/maxitor-notes@0.4.0")
    plugin = next(p for q, p in statements if q.startswith("INSERT INTO plugin ("))
    version = next(p for q, p in statements if q.startswith("INSERT INTO plugin_version ("))
    assert plugin[1] == f"pending.{result.version_id}" and plugin[5] is None  # no owner: public
    assert version[2:7] == ("0.4.0", "pkg:pypi/maxitor-notes@0.4.0", SHA, None, "draft")


@pytest.mark.parametrize("purl", ["pkg:github/acme/n@v1?file=n.whl", "pkg:npm/n@1.0.0", "pkg:pypi/n"])
async def test_only_pypi_or_a_kept_wheel_is_taken(purl: str) -> None:
    with pytest.raises(ValueError):
        await _run(purl)


@pytest.mark.parametrize(
    ("inventory", "kind", "name"),
    [
        ({"probe": "1.1.0", "probe_aux": "2.1.0"}, None, None),
        ({"probe": "1.1.0"}, "extension_missing", "probe_aux"),
        ({"probe": "2.0.0", "probe_aux": "2.1.0"}, "extension_range", "probe"),
    ],
)
def test_request_agrees_with_sdk_for_both_extensions(world, inventory, kind, name):
    site = world
    store = site.plugins
    store.requirements[store.tables["plugin_version"][0]["id"]] = [("probe", ">=1.0,<2"), ("probe_aux", ">=2.0,<3")]
    store.active = inventory.copy()
    store.pending = inventory.copy()
    notes = page(site)["marketplace"][1]
    assert notes["passport_id"] == NOTES and not notes["dependencies"]
    assert len(notes["extension_requirements"]) == 2
    status, body = act(site, NOTES, "install")
    if kind:
        assert status == 409 and body["error"] == kind and body["extension"] == name
        assert body["range"] == (">=1.0,<2" if name == "probe" else ">=2.0,<3")
        assert body["installed_version"] == inventory.get(name)
        assert store.tables["organization_plugin"] == []
    else:
        assert status == 200 and len(store.tables["organization_plugin"]) == 1
        assert page(site)["installed"][0]["extension_requirements"] == notes["extension_requirements"]
    assert store.guards == 1 and store.active == store.pending == inventory
    assert store.tables["plugin_dependency"] and all(
        d["passport_id"] != "probe" for d in store.tables["plugin_dependency"]
    )


@pytest.mark.parametrize(("verb", "initial"), [("install", None), ("retry", "failed"), ("enable", "disabled")])
@pytest.mark.parametrize(
    ("active", "selected", "error"),
    [
        (None, "1.1.0", "extension_missing"),
        ("1.0.0", "1.1.0", None),
        ("1.1.0", "1.2.0", None),
        ("2.0.0", "1.1.0", "extension_range"),
        ("1.1.0", "2.0.0", "extension_range"),
        ("1.1.0", None, "extension_missing"),
    ],
)
def test_lifecycle_rechecks_both_inventories(world, verb, initial, active, selected, error):
    site = world
    store = site.plugins
    if initial:
        assert act(site, NOTES, "install")[0] == 200
        store.set_state(org_id(site), NOTES, initial, reason="keep this failure")
    version = store.tables["plugin_version"][0]["id"]
    store.requirements[version] = [("probe", ">=1.0,<2")]
    store.active = {"probe": active} if active else {}
    store.pending = {"probe": selected} if selected else None
    before = deepcopy(store.tables)
    status, body = act(site, NOTES, verb)
    if error:
        assert status == 409 and body["error"] == error and body["extension"] == "probe"
        assert body["range"] == ">=1.0,<2" and store.tables == before
        if active == "1.1.0":
            assert body["inventory"] == "selected" and body["retryable"]
    else:
        assert status == 200 and body["state"] == ("enabled" if verb == "enable" else "installing")


def test_incomplete_selection_refuses_a_write_without_inventing_a_requirement(world):
    world.plugins.active = {"probe": "1.1.0"}
    status, body = act(world, NOTES, "install")
    assert status == 409 and body["inventory"] == "selected" and body["range"] is None
    assert not world.plugins.tables["organization_plugin"]


def test_authority_is_rechecked_under_the_organization_lock(world, monkeypatch):
    store = world.plugins
    original = store.organization_lock

    async def revoke(organization_id):
        assert store.guards == 1
        changed = await original(organization_id)
        world.storage.tables['"user"'][0]["is_admin"] = False
        return changed

    monkeypatch.setattr(store, "organization_lock", revoke)
    assert act(world, NOTES, "install")[0] == 404
    assert not store.tables["organization_plugin"] and not store.reads


def test_extension_never_creates_a_disable_dependency_or_setup_route(world):
    store = world.plugins
    store.active = store.pending = {"probe": "1.1.0"}
    store.requirements[store.tables["plugin_version"][0]["id"]] = [("probe", ">=1,<2")]
    store.offer("io.example.probe", "probe", "Unrelated plugin")
    for passport in (NOTES, "io.example.probe"):
        assert act(world, passport, "install")[0] == 200
        store.set_state(org_id(world), passport, "enabled")
    assert act(world, "io.example.probe", "disable")[0] == 200
    assert world.client.post("/api/v1/extensions/setup", json={"extension": "probe"}).status_code == 404
    assert store.active == store.pending == {"probe": "1.1.0"}


def _preview(w, headers, plugin="org.catalog", operation="disable", code="atlas"):
    return w.client.post(
        "/api/v1/plugins/preview", json=dict(code=code, passport_id=plugin, operation=operation), headers=headers
    )


def _bound(w, code="atlas"):
    tab = w.client.post("/api/v1/presence/bind", json={"code": code}, headers={"Origin": "http://localhost:3000"})
    return {"x-maxitor-tab": tab.json()["binding"], "x-maxitor-tab-revision": "0"}


def test_preview_private_and_required_only(world):
    from tests.test_plugins_page import CODE, SECRET, TASKS

    headers = _bound(world, CODE)
    assert _preview(world, headers, SECRET, "install", CODE).status_code == 404
    required = _preview(world, headers, TASKS, "install", CODE).json()
    assert required["blocked"] == [NOTES] and not required["review"]
    assert _preview(world, headers, NOTES, "install", CODE).json()["effects"] == []
    assert not world.plugins.tables["organization_plugin"]
    assert act(world, NOTES, "install")[0] == 200


def test_admin_sees_incoming_outside_filter_and_independent_page_outcomes():
    from tests.optional_fixture import pair

    w = pair()
    headers = _bound(w)
    url = "/api/v1/organizations/atlas/plugins"
    detail = w.client.get(url + "/org.board").json()
    (edge,) = detail["optional_dependencies"]
    assert edge["consumer_state"] == edge["provider_state"] == "enabled"
    assert any(page["parent"] == "catalog:items" for page in edge["pages"])
    assert edge["reason"] == "connected" and edge["provider"] == "org.catalog" and not detail["dependencies"]
    assert {p["id"]: p["reason"] for p in edge["pages"]} == {
        "board:summary": "visible",
        "board:detail": "visible",
        "board:other": "target",
    }
    rows = w.client.get(url + "?query=Catalog").json()["installed"]
    assert len(rows) == 1 and not rows[0]["depends_on"]
    assert rows[0]["optional_dependencies"][0]["consumer"] == "org.board"
    plan = _preview(w, headers).json()
    (effect,) = plan["effects"]
    assert effect["before"] == edge
    assert effect["after"]["reason"] == "disabled" and effect["after"]["pages"][0]["reason"] != "visible"
    for u in w.storage.tables['"user"']:
        u["is_admin"] = False
    assert _preview(w, headers).status_code == w.client.get(url + "/org.board").status_code == 404


@pytest.mark.parametrize("case", ["missing", "disabled", "version", "approval"])
def test_admin_reason_for_unavailable_provider(case):
    from tests.optional_fixture import pair, selected

    w = pair()
    row = selected(w, "catalog")
    release = w.plugins._version_of(row["plugin_version_id"])
    if case == "version":
        release["version"] = "2.0.0"
    elif case == "approval":
        release["protected"] = True
    else:
        row["state"] = "removed" if case == "missing" else case
    response = w.client.get("/api/v1/organizations/atlas/plugins/org.board")
    assert response.json()["optional_dependencies"][0]["reason"] == case


def test_optional_preview_rechecks_tab_operation_organization_and_period_before_any_write():
    from datetime import timedelta

    from tests.optional_fixture import pair, selected

    w = pair()
    tab = _bound(w)
    provider = selected(w, "catalog")
    consumer = selected(w, "board")
    draft = _preview(w, tab)
    assert draft.status_code == 200, draft.text
    proof = draft.json()["review"]
    assert proof and provider["state"] == "enabled"
    url = "/api/v1/plugins/disable"
    body = dict(code="atlas", passport_id="org.catalog")
    assert w.client.post(url, json=body, headers=tab).status_code == 409
    body.update(review=proof)
    for headers, params in [
        (_bound(w), body),
        (tab, dict(body, passport_id="org.board")),
        (_bound(w, "other"), dict(body, code="other")),
    ]:
        assert w.client.post(url, json=params, headers=headers).status_code == 409
    consumer["updated_at"] = w.plugins.clock + timedelta(seconds=1)
    assert w.client.post(url, json=body, headers=tab).json()["error"] == "stale_review"
    assert selected(w, "catalog")["state"] == "enabled"
    first = _preview(w, tab).json()["review"]
    assert first != proof
    confirmed = dict(body, review=first)
    assert w.client.post(url, json=confirmed, headers=tab).status_code == 200
    assert w.client.post(url, json=confirmed, headers=tab).status_code == 409
    assert w.client.post("/api/v1/plugins/enable", json=confirmed, headers=tab).status_code == 409
    new = _preview(w, tab, operation="enable").json()
    assert (
        w.client.post("/api/v1/plugins/enable", json=dict(body, review=new["review"]), headers=tab).status_code == 200
    )
    assert w.client.post(url, json=confirmed, headers=tab).status_code == 409


def test_preview_returns_a_closed_cycle_without_issuing_a_proof():
    from tests.optional_fixture import pair, selected

    w = pair()
    provider = selected(w, "catalog")
    provider["state"] = "disabled"
    w.plugins.tables["plugin_optional_dependencies"].append(
        dict(
            plugin_version_id=provider["plugin_version_id"],
            passport_id="org.board",
            provider_name="board",
            version_range=">=1",
        )
    )
    result = _preview(w, _bound(w), operation="enable").json()
    assert result["cycle"] == ["org.board", "org.catalog", "org.board"]
    assert not result["review"] and provider["state"] == "disabled"


@pytest.mark.parametrize("op", ["install", "retry"])
def test_install_and_retry_bind_the_exact_optional_release(op):
    from tests.optional_fixture import pair, selected

    w = pair()
    row = selected(w, "board")
    row["state"] = "removed" if op == "install" else "failed"
    tab = _bound(w)
    plan = _preview(w, tab, "org.board", op).json()
    assert plan["effects"][0]["after"]["reason"] == "connected"
    args = dict(code="atlas", passport_id="org.board", review=plan["review"])
    release = w.plugins._version_of(row["plugin_version_id"])
    release["sha256"] = "b" * 64
    assert w.client.post("/api/v1/plugins/" + op, json=args, headers=tab).status_code == 409
    assert row["state"] != "installing"
    args["review"] = _preview(w, tab, "org.board", op).json()["review"]
    assert w.client.post("/api/v1/plugins/" + op, json=args, headers=tab).json() == {"state": "installing"}


def test_removal_names_every_required_consumer_even_outside_the_enabled_tree():
    from uuid import uuid4

    from tests import optional_fixture as f
    from tests.test_plugin_removal_admission import live_tab, request

    w = f.pair()
    source = f.selected(w, "catalog")
    for state in ("removing", "disabled", "failed", "enabled", "installing", "removed"):
        release = w.plugins.offer("org." + state, state, state.title(), needs=("org.catalog",))
        w.plugins.tables["organization_plugin"].append(dict(
            source, id=str(uuid4()), plugin_id=w.plugins._version_of(release)["plugin_id"],
            plugin_version_id=release, state=state,
        ))
    extra = w.plugins.offer("org.elsewhere", "elsewhere", "Elsewhere", needs=("org.catalog",))
    w.plugins.tables["organization_plugin"].append(dict(
        f.selected(w, "catalog", "other"), id=str(uuid4()), plugin_id=w.plugins._version_of(extra)["plugin_id"],
        plugin_version_id=extra,
    ))
    snapshot = deepcopy(w.plugins.tables)
    with live_tab(w) as headers:
        reply = w.client.post("/api/v1/plugins/preview", json=request(w), headers=headers)
        assert reply.is_success, reply.text
        result = reply.json()
        expected = ["disabled", "enabled", "installing", "removing"]
        assert result["blocked"] == ["org." + s for s in expected]
        assert result["removal"]["required_by"] == [
            {"passport_id": "org." + s, "title": s.title(), "state": s} for s in expected
        ]
        assert result["refusal"] == "needed_by" and not result["review"]
        assert "storage_unavailable" in result["removal"]["reasons"]
        assert result["removal"]["surviving_pages"][0]["id"] == "board:home"
        assert w.plugins.tables == snapshot
        assert _preview(w, headers).json()["blocked"] == ["org.enabled"]


def test_removal_distinguishes_optional_calls_attachments_and_independent_pages():
    from uuid import uuid4

    from tests import optional_fixture as f
    from tests.test_plugin_removal_admission import live_tab, request

    w = f.pair()
    maps = w.plugins.offer("org.maps", "maps", "Maps", deployed=True, sections=(("Map", "/"),))
    w.plugins.tables["organization_plugin"].append(dict(
        f.selected(w, "catalog"), id=str(uuid4()), plugin_id=w.plugins._version_of(maps)["plugin_id"],
        plugin_version_id=maps,
    ))
    w.plugins.tables["plugin_optional_dependencies"].append(dict(
        plugin_version_id=f.selected(w, "board")["plugin_version_id"], passport_id="org.maps",
        provider_name="maps", version_range=">=1,<2",
    ))
    snapshot = deepcopy(w.plugins.tables)
    with live_tab(w) as headers:
        body = w.client.post("/api/v1/plugins/preview", json=request(w), headers=headers).json()
        effect, = body["effects"]
        assert effect["before"]["reason"] == "connected" and effect["after"]["reason"] == "missing"
        assert effect["after"]["provider_state"] == "removing"
        assert {p["id"] for p in body["removal"]["lost_pages"]} == {"board:summary", "board:detail"}
        assert {p["id"] for p in body["removal"]["surviving_pages"]} == {"board:home"}
        assert body["removal"]["lost_calls"] == [{"consumer": "org.board", "provider": "org.catalog"}]
        assert not body["blocked"] and not body["review"]
        assert snapshot == w.plugins.tables


@pytest.mark.parametrize("state", ["failed", "removed"])
def test_removal_omits_inactive_optional_consumers(state):
    from tests import optional_fixture as f
    from tests.test_plugin_removal_admission import live_tab, request

    w = f.pair()
    f.selected(w, "board")["state"] = state
    with live_tab(w) as headers:
        reply = w.client.post("/api/v1/plugins/preview", json=request(w), headers=headers)
        assert reply.is_success, reply.text
        assert not reply.json()["effects"] and not reply.json()["removal"]["lost_calls"]


@pytest.mark.parametrize("operation", ["install", "retry"])
def test_proposal_rechecks_required_provider_after_lifecycle_guard(monkeypatch, operation):
    from tests import optional_fixture as f

    w = f.pair()
    store = w.plugins
    provider = f.selected(w, "catalog")
    store.offer("org.consumer", "consumer", "Consumer", needs=("org.catalog",))
    payload = {"code": "atlas", "passport_id": "org.consumer"}
    if operation == "retry":
        assert w.client.post("/api/v1/plugins/install", json=payload).is_success
        store.set_state(provider["organization_id"], "org.consumer", "failed")
    before = len(store.versions["organization_plugin_versions"])
    guards = []

    async def compete(org, *, exclusive):
        guards.append((org, exclusive))
        if exclusive:
            provider["state"] = "removing"

    monkeypatch.setattr(store, "lifecycle_guard", compete)
    response = w.client.post("/api/v1/plugins/" + operation, json=payload)
    assert guards == [(provider["organization_id"], True)]
    assert response.status_code == 409 and response.json()["error"] == "missing_dependency", response.text
    assert len(store.versions["organization_plugin_versions"]) == before
    if operation == "retry":
        assert f.selected(w, "consumer")["state"] == "failed"
    provider["state"] = "removed"
    assert w.client.post("/api/v1/plugins/" + operation, json=payload).status_code == 409
