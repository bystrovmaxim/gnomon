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


def test_provider_disable_counts_once_and_rechecks_arrivals_after_a_drain(monkeypatch):
    from maxitor.core.extension_api.delivery import PendingResult

    from tests.optional_fixture import selected
    from tests.test_event_preview import event_pair

    site = event_pair()
    tab = _bound(site)
    (original,) = site.plugins.intervals
    boundary, blocked = 41, 0

    async def inspect(request):
        assert request.writers == ("org.catalog",) and not request.periods
        assert request.subscriber == "org.board"
        return PendingResult(
            blocked={"ItemAddedEvent": blocked} if blocked else {},
            by_writer={"org.catalog": blocked},
            in_flight={"org.catalog": int(bool(blocked))},
            boundary=boundary,
            digest="e" * 64,
        )

    monkeypatch.setattr(site.intake, "pending", inspect)
    url = "/api/v1/plugins/disable"
    command = dict(code="atlas", passport_id="org.catalog")
    first = _preview(site, tab).json()
    assert first["review"] and first["event_effects"][0]["after"][0]["reason"] == "disabled"
    boundary, blocked = 44, 3
    refused = _preview(site, tab).json()
    assert refused["refusal"] == "pending_events" and not refused["review"] and refused["pending_events"] == 3
    (effect,) = refused["event_effects"]
    assert (effect["affected"], effect["in_flight"]) == (3, 1)
    stale = dict(command, review=first["review"])
    assert site.client.post(url, json=stale, headers=tab).json()["error"] == "pending_events"
    blocked = 0
    assert site.client.post(url, json=stale, headers=tab).json()["error"] == "stale_review"
    assert selected(site, "catalog")["state"] == "enabled" and site.plugins.intervals == [original]
    fresh = _preview(site, tab).json()["review"]
    assert fresh and fresh != first["review"]
    assert site.client.post(url, json=dict(command, review=fresh), headers=tab).status_code == 200
    assert site.plugins.intervals[0].ended_at == selected(site, "catalog")["updated_at"]
    enable = _preview(site, tab, operation="enable").json()
    assert enable["event_effects"][0]["after"][0]["status"] == "active"
    assert site.client.post(
        "/api/v1/plugins/enable", json=dict(command, review=enable["review"]), headers=tab
    ).is_success
    first, new = site.plugins.intervals
    assert new.id != first.id and new.started_at > first.ended_at


def test_unavailable_pending_inspection_cannot_authorize_a_disable():
    from tests.optional_fixture import selected
    from tests.test_event_preview import event_pair

    site = event_pair()
    review = _preview(site, _bound(site)).json()
    assert review["refusal"] == "events_unavailable" and not review["review"]
    assert review["event_effects"][0]["before"][0]["status"] == "active"
    assert selected(site, "catalog")["state"] == "enabled"


@pytest.mark.parametrize(("active", "chosen"), [("1.4.0", "1.5.0"), ("1.5.0", "1.4.0")])
def test_an_optional_receiver_cannot_activate_on_an_older_binding_even_with_a_wide_requirement(active, chosen):
    from tests.optional_fixture import selected
    from tests.test_event_preview import event_pair

    site = event_pair()
    row = selected(site, "board")
    row["state"] = "disabled"
    site.plugins.intervals.clear()
    site.plugins.requirements[row["plugin_version_id"]] = [("events", ">=1,<2")]
    site.plugins.active = {"events": active}
    site.plugins.pending = {"events": chosen}
    headers = _bound(site)
    plan = _preview(site, headers, plugin="org.board", operation="enable").json()
    assert plan["refusal"] == "extension_range" and not plan["review"]
    request = dict(code="atlas", passport_id="org.board", review="a" * 64)
    assert (
        site.client.post("/api/v1/plugins/enable", json=request, headers=headers).json()["error"] == "extension_range"
    )
    assert row["state"] == "disabled" and not site.plugins.intervals


@pytest.mark.parametrize("plugin", ["board", "catalog"])
def test_either_installation_order_previews_only_eligible_rules_and_queues_no_coverage(plugin):
    from tests.optional_fixture import selected
    from tests.test_event_preview import event_pair

    site = event_pair()
    selected(site, plugin)["state"] = "removed"
    site.plugins.intervals.clear()
    headers = _bound(site)
    key = "org." + plugin
    preview = _preview(site, headers, plugin=key, operation="install")
    assert preview.is_success, preview.text
    result = preview.json()
    (effect,) = result["event_effects"]
    assert [r["status"] for r in effect["after"]] == ["active", "incompatible"]
    assert result["review"] and not result["refusal"]
    command = dict(code="atlas", passport_id=key, review=result["review"])
    response = site.client.post("/api/v1/plugins/install", json=command, headers=headers)
    assert response.json() == {"state": "installing"}
    assert not site.plugins.intervals
