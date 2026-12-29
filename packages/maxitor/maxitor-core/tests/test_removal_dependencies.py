"""Check incoming requirements and optional calls across removal and installation."""

from __future__ import annotations

from copy import deepcopy

import pytest

from tests.test_plugins_marketplace import _preview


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
