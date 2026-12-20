"""Event coverage in marketplace review, pending-work checks and activation."""

import pytest
from maxitor.core.extension_api.delivery import PendingResult

from tests.optional_fixture import selected
from tests.test_event_preview import event_pair
from tests.test_plugins_marketplace import _bound, _preview


def test_provider_disable_counts_once_and_rechecks_arrivals_after_a_drain(monkeypatch):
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
    site = event_pair()
    review = _preview(site, _bound(site)).json()
    assert review["refusal"] == "events_unavailable" and not review["review"]
    assert review["event_effects"][0]["before"][0]["status"] == "active"
    assert selected(site, "catalog")["state"] == "enabled"


@pytest.mark.parametrize(("active", "chosen"), [("1.4.0", "1.5.0"), ("1.5.0", "1.4.0")])
def test_an_optional_receiver_cannot_activate_on_an_older_binding_even_with_a_wide_requirement(active, chosen):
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
