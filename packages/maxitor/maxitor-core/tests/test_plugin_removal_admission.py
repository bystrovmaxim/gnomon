"""Read-only removal reviews through the browser adapter. No cleanup worker runs here."""

from copy import deepcopy
from uuid import UUID, uuid4

import pytest

from tests import optional_fixture as f
from tests.removal_admission_fixtures import CONFIRM, PREVIEW, live_tab, request
from tests.removal_admission_fixtures import inspected as inspected


@pytest.mark.parametrize("state", ["enabled", "disabled"])
def test_review_exact_installation_and_cancel_without_changing_the_selection(inspected, state):
    w = f.pair()
    target = f.selected(w, "catalog")
    target["state"] = state
    original = deepcopy(w.plugins.tables)
    with live_tab(w) as headers:
        row = next(r for r in w.client.get("/api/v1/organizations/atlas/plugins").json()["installed"]
                   if r["passport_id"] == "org.catalog")
        assert row["installation_id"] == target["id"]
        response = w.client.post(PREVIEW, json=request(w), headers=headers)
        assert response.status_code == 200, response.text
        body = response.json()
        details = body["removal"]
        assert details["installation_id"] == target["id"] and details["state"] == state
        assert (details["name"], details["title"], details["organization"]) == ("catalog", "Catalog", "atlas")
        assert details["storage_status"] == "verified" and details["managed"]
        assert details["reference_status"] == "clear" and not details["required_by"]
        assert details["closing_deliveries"] == details["closing_in_flight"] == 0
        assert body["review"] and not body["refusal"] and not body["blocked"]
        assert "layout_digest" not in response.text and "schema_name" not in response.text
        assert inspected[0].installation == UUID(target["id"])
        assert inspected[0].organization == UUID(target["organization_id"])
        assert inspected[0].release == UUID(target["plugin_version_id"])
        assert len(inspected) == 1
        assert w.client.post(CONFIRM, headers=headers, json={}).status_code == 404
    assert w.plugins.tables == original and not w.plugins.versions["organization_plugin_versions"]


@pytest.mark.parametrize("cause", ["absent", "other_org", "reinstalled", "bad_state", "wrong_passport", "missing_tab"])
def test_refuse_before_private_inspection(inspected, cause):
    w = f.pair()
    with live_tab(w) as headers:
        body = request(w)
        if cause == "absent":
            del body["installation_id"]
        elif cause == "other_org":
            body["installation_id"] = f.selected(w, "catalog", "other")["id"]
        elif cause == "reinstalled":
            f.selected(w, "catalog")["id"] = str(uuid4())
        elif cause == "bad_state":
            f.selected(w, "catalog")["state"] = "installing"
        elif cause == "wrong_passport":
            body["passport_id"] = "org.board"
        else:
            headers["x-maxitor-tab"] = ""
        snapshot = deepcopy(w.plugins.tables)
        result = w.client.post(PREVIEW, headers=headers, json=body)
        assert result.status_code in (400, 403, 404, 409, 422), result.text
        assert not inspected and snapshot == w.plugins.tables


@pytest.mark.parametrize("mode", ["guest", "not_member", "not_admin", "stale", "follow", "at", "diff", "side_by_side"])
def test_only_current_administrators_in_live_tabs_can_review(inspected, mode):
    from maxitor.core.presence.following import Following

    w = f.pair()
    with live_tab(w) as headers:
        binding = headers["x-maxitor-tab"]
        tab = w.presence.tabs[binding]
        user = next(r for r in w.storage.tables['"user"'] if r["organization_id"] == tab.organization)
        if mode == "guest":
            w.client.cookies.clear()
        elif mode == "not_member":
            user["status"] = "blocked"
        elif mode == "not_admin":
            user["is_admin"] = False
        elif mode == "stale":
            headers["x-maxitor-tab-revision"] = "1"
        elif mode == "follow":
            w.presence.forests.setdefault(tab.organization, Following()).follow(tab.account, "leader", binding)
        else:
            tab.query = "at=2026-01-02" if mode == "at" else f"mode={mode}&from=2026-01-01"
        response = w.client.post(PREVIEW, headers=headers, json=request(w))
        assert response.status_code in (401, 403, 404), response.text
        assert not inspected


def test_old_history_and_reinstalled_plugin_have_distinct_ids():
    w = f.pair()
    old = f.selected(w, "catalog")
    old["state"] = "removed"
    new = dict(old, id=str(uuid4()), state="enabled")
    w.plugins.tables["organization_plugin"].append(new)
    result = w.client.get("/api/v1/organizations/atlas/plugins?query=Catalog").json()
    assert result["removed"][0]["installation_id"] == old["id"]
    assert result["installed"][0]["installation_id"] == new["id"]
