"""A one-use confirmation belongs to the reviewed installation, administrator and writable tab."""

from copy import deepcopy
from uuid import uuid4

import pytest

from tests import optional_fixture as f
from tests.removal_admission_fixtures import CONFIRM, PREVIEW, confirmation, live_tab, request
from tests.removal_admission_fixtures import inspected as inspected
from tests.test_presence import ORIGIN, attach, join, view


@pytest.fixture
def admission(monkeypatch, inspected):
    """Mount only the one-use check on an isolated adapter, without a destructive handler."""
    from maxitor.core import server
    from maxitor.core.plugins.actions.check_removal_review_action import CheckRemovalReviewAction

    register = server.register_http

    def isolated(adapter, settings, shared):
        register(adapter, settings, shared)
        adapter.post(
            CONFIRM, CheckRemovalReviewAction,
            connections={key: shared[key] for key in server.declared_keys(CheckRemovalReviewAction)},
            auth_coordinator=server.WriteAuthCoordinator(settings.session_secret, shared["presence"], shared["core"]),
        )

    monkeypatch.setattr(server, "register_http", isolated)
    return f.pair()


def test_typed_name_is_exact_and_only_a_matching_confirmation_consumes_admission(admission):
    w = admission
    before = deepcopy(w.plugins.tables)
    with live_tab(w) as headers:
        valid = confirmation(w, headers)
        for name in ("", " ", "catalog ", " catalog", "cat", "Catalog", "CATALOG", "board", "catalog\n"):
            reply = w.client.post(CONFIRM, headers=headers, json=dict(valid, name=name))
            assert reply.status_code in (409, 422), reply.text
        for changes in ({"review": ""}, {"review": "0" * 64}, {"passport_id": "org.board"},
                        {"installation_id": f.selected(w, "catalog", "other")["id"]}):
            reply = w.client.post(CONFIRM, headers=headers, json={**valid, **changes})
            assert reply.status_code in (404, 409, 422), reply.text
        assert w.client.post(CONFIRM, headers=headers, json=valid).is_success
        assert w.client.post(CONFIRM, headers=headers, json=valid).status_code == 409
        assert w.plugins.tables == before


def test_a_revoked_admin_and_a_former_follow_revision_cannot_confirm(admission):
    from maxitor.core.presence.following import Following

    w = admission
    with live_tab(w) as headers:
        body = confirmation(w, headers)
        binding = headers["x-maxitor-tab"]
        tab = w.presence.tabs[binding]
        user = next(r for r in w.storage.tables['"user"'] if r["organization_id"] == tab.organization)
        user["is_admin"] = False
        assert w.client.post(CONFIRM, headers=headers, json=body).status_code == 404
        user["is_admin"] = True
        forest = w.presence.forests.setdefault(tab.organization, Following())
        forest.follow(tab.account, "leader", binding)
        w.presence.write_versions[binding] = 1
        assert w.client.post(CONFIRM, headers=headers, json=body).status_code == 403
        forest.unlink(tab.account)
        w.presence.write_versions[binding] = 2
        assert w.client.post(CONFIRM, headers=headers, json=body).status_code == 403
        headers["x-maxitor-tab-revision"] = "2"
        assert w.client.post(CONFIRM, headers=headers, json=body).status_code == 409
        fresh = confirmation(w, headers)
        assert fresh["review"] != body["review"]
        assert w.client.post(CONFIRM, headers=headers, json=fresh).is_success


def test_replaced_and_reinstalled_reviews_cannot_be_replayed(admission):
    w = admission
    with live_tab(w) as headers:
        stale = confirmation(w, headers)
        valid = confirmation(w, headers)
        assert valid != stale
        assert w.client.post(CONFIRM, headers=headers, json=stale).status_code == 409
        selected = f.selected(w, "catalog")
        selected["id"] = str(uuid4())
        assert w.client.post(CONFIRM, headers=headers, json=valid).status_code == 409
        assert w.client.post(CONFIRM, headers=headers, json=confirmation(w, headers)).is_success


def test_follow_roundtrip_through_live_sockets_retires_the_original_decision(admission):
    from tests.test_follow import report, result

    w = admission
    endpoint = "/api/v1/organizations/atlas/presence"
    page = "/core/settings/plugins"
    with w.client, w.client.websocket_connect(endpoint, headers=ORIGIN) as leader:
        attach(leader, join(w, "atlas"))
        target = report(leader, page)["self"]
        email = "other-admin@example.org"
        invitation = w.client.post(
            "/api/v1/organizations/invitations", json={"code": "atlas", "email": email, "is_admin": True}
        ).json()["invitation"]
        w.signed(w.sign_up(email=email, name="Second"))
        assert w.client.post("/api/v1/invitations/accept", json={"invitation_id": invitation["id"]}).is_success
        with w.client.websocket_connect(endpoint, headers=ORIGIN) as follower:
            binding = join(w, "atlas")
            attach(follower, binding)
            state = report(follower, page)
            headers = {"x-maxitor-tab": binding, "x-maxitor-tab-revision": "0"}
            valid = confirmation(w, headers)
            follower.send_json({"type": "follow", "target": target, "revision": state["revision"], "request_id": "start"})
            started = result(follower)
            assert started["status"] == "ok"
            assert w.client.post(CONFIRM, headers=headers, json=valid).status_code == 403
            follower.send_json({"type": "follow", "target": None, "revision": started["revision"], "request_id": "end"})
            assert result(follower)["status"] == "ok"
            assert w.client.post(CONFIRM, headers=headers, json=valid).status_code == 403
            headers["x-maxitor-tab-revision"] = str(w.presence.write_versions[binding])
            assert w.client.post(CONFIRM, headers=headers, json=valid).status_code == 409
            assert w.client.post(CONFIRM, headers=headers, json=confirmation(w, headers)).is_success


def test_a_superseding_blocked_preview_retires_the_first_proof(admission):
    w = admission
    with live_tab(w) as headers:
        valid = confirmation(w, headers)
        release = w.plugins.offer("org.tasks", "tasks", "Tasks", needs=("org.catalog",))
        dependency = dict(
            f.selected(w, "catalog"), id=str(uuid4()), plugin_id=w.plugins._version_of(release)["plugin_id"],
            plugin_version_id=release, state="installing",
        )
        w.plugins.tables["organization_plugin"].append(dependency)
        preview = w.client.post(PREVIEW, headers=headers, json=request(w)).json()
        assert preview["refusal"] == "needed_by" and not preview["review"]
        dependency["state"] = "failed"
        assert w.client.post(CONFIRM, headers=headers, json=valid).status_code == 409
        assert w.client.post(CONFIRM, headers=headers, json=confirmation(w, headers)).is_success


def test_consumed_attempt_stays_spent_after_a_temporary_dependency(admission):
    """Exercise consumption and the independent registry decision before final acceptance exists."""
    w = admission
    with live_tab(w) as headers:
        valid = confirmation(w, headers)
        release = w.plugins.offer("org.tasks", "tasks", "Tasks", needs=("org.catalog",))
        dependency = dict(
            f.selected(w, "catalog"), id=str(uuid4()), plugin_id=w.plugins._version_of(release)["plugin_id"],
            plugin_version_id=release, state="installing",
        )
        w.plugins.tables["organization_plugin"].append(dependency)
        assert w.client.post(CONFIRM, headers=headers, json=valid).is_success
        # A separate tab reads the blocker without replacing the original tab's proof.
        other = join(w, "atlas")
        with w.client.websocket_connect("/api/v1/organizations/atlas/presence", headers=ORIGIN) as socket:
            attach(socket, other)
            assert view(socket, "/core/settings/plugins")["people"]
            second = {**headers, "x-maxitor-tab": other}
            blocked = w.client.post(PREVIEW, headers=second, json=request(w)).json()
            assert blocked["refusal"] == "needed_by" and not blocked["review"]
        dependency["state"] = "failed"
        assert w.client.post(CONFIRM, headers=headers, json=valid).status_code == 409
        assert w.client.post(CONFIRM, headers=headers, json=confirmation(w, headers)).is_success
