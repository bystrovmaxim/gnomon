"""Read-only removal reviews through the browser adapter. No cleanup worker runs here."""

from contextlib import contextmanager
from copy import deepcopy
from uuid import UUID, uuid4

import pytest
from maxitor.core.plugins.actions.inspect_removal_scope_action import InspectRemovalScopeResult
from maxitor.core.plugins.removal_inspection_controller import RemovalInspectionController
from maxitor.core.plugins.verified_removal_release import VerifiedRemovalRelease

from tests import optional_fixture as f
from tests.test_presence import ORIGIN, attach, join, view

PREVIEW = "/api/v1/plugins/preview"
CONFIRM = "/test/consume-review"
REMOVE = "/api/v1/plugins/remove"


def request(w, name="catalog", **changes):
    return {
        "code": "atlas", "passport_id": "org." + name, "installation_id": f.selected(w, name)["id"],
        "operation": "remove", **changes,
    }


@contextmanager
def live_tab(w):
    with w.client:
        binding = join(w, "atlas")
        with w.client.websocket_connect("/api/v1/organizations/atlas/presence", headers=ORIGIN) as socket:
            attach(socket, binding)
            assert view(socket, "/core/settings/plugins")["people"]
            yield {"x-maxitor-tab": binding, "x-maxitor-tab-revision": "0"}


@pytest.fixture
def inspected(monkeypatch):
    visits = []

    async def inspect(_controller, params):
        visits.append(params)
        return InspectRemovalScopeResult(
            operation_id=params.operation_id, verified=True, worker_ready=True,
            releases=(VerifiedRemovalRelease(
                release=params.release, wheel_digest="a" * 64, layout_digest="b" * 64, managed=True,
            ),),
        )

    monkeypatch.setattr(RemovalInspectionController, "inspect", inspect)
    return visits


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


@pytest.mark.parametrize("failure", ["offline", "ambiguous", "wrong_digest", "no_worker", "external", "mixed"])
def test_preflight_returns_safe_storage_coverage_outside_the_transaction(monkeypatch, failure):
    w = f.pair()
    active = False
    begin, commit = w.plugins.begin, w.plugins.commit

    async def entering():
        nonlocal active
        await begin()
        active = True

    async def leaving():
        nonlocal active
        await commit()
        active = False

    async def inspect(controller, params):
        assert not active
        if failure == "offline":
            return None
        releases = [VerifiedRemovalRelease(
            release=params.release, wheel_digest=("c" if failure == "wrong_digest" else "a") * 64,
            layout_digest="d" * 64, managed=failure != "external",
        )]
        if failure == "mixed":
            releases.append(VerifiedRemovalRelease(
                release=uuid4(), wheel_digest="e" * 64, layout_digest="f" * 64, managed=False,
            ))
        return InspectRemovalScopeResult(
            operation_id=params.operation_id, verified=failure != "ambiguous", worker_ready=failure != "no_worker",
            releases=() if failure == "ambiguous" else tuple(releases),
        )

    monkeypatch.setattr(w.plugins, "begin", entering)
    monkeypatch.setattr(w.plugins, "commit", leaving)
    monkeypatch.setattr(RemovalInspectionController, "inspect", inspect)
    with live_tab(w) as headers:
        response = w.client.post(PREVIEW, headers=headers, json=request(w))
        assert response.is_success, response.text
        body = response.json()
        info = body["removal"]
        if failure in ("external", "mixed"):
            assert info["external"] and info["managed"] == (failure == "mixed")
            assert info["storage_status"] == "verified" and body["review"]
        else:
            assert not body["review"] and body["refusal"] in ("storage_unavailable", "storage_unverified", "removal_unavailable")
            assert info["storage_status"] == {
                "offline": "unavailable", "no_worker": "verified",
            }.get(failure, "unverified")


def test_old_history_and_reinstalled_plugin_have_distinct_ids():
    w = f.pair()
    old = f.selected(w, "catalog")
    old["state"] = "removed"
    new = dict(old, id=str(uuid4()), state="enabled")
    w.plugins.tables["organization_plugin"].append(new)
    result = w.client.get("/api/v1/organizations/atlas/plugins?query=Catalog").json()
    assert result["removed"][0]["installation_id"] == old["id"]
    assert result["installed"][0]["installation_id"] == new["id"]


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


def confirmation(w, headers, name="catalog"):
    body = request(w, name)
    reply = w.client.post(PREVIEW, headers=headers, json=body)
    assert reply.is_success and reply.json()["review"], reply.text
    del body["operation"]
    return dict(body, name=name, review=reply.json()["review"])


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


@pytest.mark.parametrize("role", ["provider", "recipient", "unavailable", "inconsistent"])
def test_delivery_effects_do_not_skip_or_move_work_during_review(monkeypatch, inspected, role):
    from maxitor.core.extension_api.delivery import PendingResult

    from tests.test_event_preview import event_pair

    w = event_pair()
    snapshot = deepcopy(w.plugins.intervals)
    received = []
    disconnected = w.intake.pending

    async def pending(check):
        received.append(check)
        if role == "unavailable":
            return await disconnected(check)
        return PendingResult(
            blocked={"ItemAddedEvent": 2}, by_writer={"org.catalog": 1 if role == "inconsistent" else 2},
            in_flight={"org.catalog": 1}, boundary=99, digest="c" * 64,
        )

    monkeypatch.setattr(w.intake, "pending", pending)
    with live_tab(w) as headers:
        name = "board" if role == "recipient" else "catalog"
        reply = w.client.post(PREVIEW, headers=headers, json=request(w, name))
        assert reply.is_success, reply.text
        result = reply.json()
        check, = received
        assert check.subscriber == "org.board" and check.since == w.plugins.clock
        assert w.plugins.intervals == snapshot
        assert "ItemAddedEvent" not in result["removal"]["reasons"] and "c" * 64 not in reply.text
        if role == "recipient":
            assert not (check.rules or check.grant or check.periods or check.writers or check.journal)
            assert result["removal"]["closing_deliveries"] == 2 and result["removal"]["closing_in_flight"] == 1
            assert result["review"] and not result["pending_events"]
        elif role == "provider":
            assert check.writers == ("org.catalog",)
            assert result["pending_events"] == 2 and not result["removal"]["closing_deliveries"]
            assert not result["review"] and result["refusal"] == "pending_events"
        else:
            assert not result["review"] and "events_unavailable" in result["removal"]["reasons"]


@pytest.mark.parametrize("change", ["membership", "provider", "dependent", "view"])
def test_stale_inspection_never_publishes_a_new_review(monkeypatch, inspected, change):
    w = f.pair()
    inspect = RemovalInspectionController.inspect
    with live_tab(w) as headers:
        target = f.selected(w, "catalog")
        tab = w.presence.tabs[headers["x-maxitor-tab"]]

        async def change_while_inspecting(controller, params):
            if change == "membership":
                next(u for u in w.storage.tables['"user"'] if u["organization_id"] == tab.organization)["is_admin"] = False
            elif change == "provider":
                target["state"] = "disabled"
            elif change == "view":
                tab.query = "mode=diff"
            else:
                release = w.plugins.offer("org.tasks", "tasks", "Tasks", needs=("org.catalog",))
                w.plugins.tables["organization_plugin"].append(dict(
                    target, id=str(uuid4()), plugin_id=w.plugins._version_of(release)["plugin_id"],
                    plugin_version_id=release, state="installing",
                ))
            return await inspect(controller, params)

        monkeypatch.setattr(RemovalInspectionController, "inspect", change_while_inspecting)
        reply = w.client.post(PREVIEW, headers=headers, json=request(w))
        assert reply.status_code in (403, 404, 409), reply.text
        assert not tab.removal_review or not tab.removal_review.proof
        assert len(inspected) == 1


def test_a_hidden_reference_cannot_be_cleared_on_declarations_alone(inspected):
    import json

    w = f.pair()
    w.plugins._version_of(f.selected(w, "catalog")["plugin_version_id"])["reference_targets"] = json.dumps([
        {"id": str(uuid4()), "target_type": "item", "contract_version": 1},
    ])
    with live_tab(w) as headers:
        result = w.client.post(PREVIEW, headers=headers, json=request(w)).json()
        assert result["removal"]["reference_status"] == "unverified"
        assert not result["review"] and result["refusal"] == "reference_unverified"


def test_private_inventory_allows_unused_target_but_rejects_replayed_evidence(inspected, monkeypatch):
    import json

    from maxitor_plugin_sdk.references import ReferenceObject
    from maxitor_plugin_sdk.references.reference_inventory import ReferenceInventory
    from maxitor_plugin_sdk.references.reference_participant import ReferenceParticipant

    w = f.pair()
    target = f.selected(w, "catalog")
    w.plugins._version_of(target["plugin_version_id"])["reference_targets"] = json.dumps([
        {"id": str(uuid4()), "target_type": "item", "contract_version": 1},
    ])
    item = ReferenceObject(type="item", key="restricted-record", lifetime=uuid4())
    inspect = RemovalInspectionController.inspect
    evidence = []

    async def current(controller, params):
        answer = await inspect(controller, params)
        assert params.participants == (params.installation,)
        if not evidence:
            party = ReferenceParticipant(
                params.organization, params.installation, params.release, "a" * 64,
                target.get("updated_at") or target["created_at"], ("owner",),
            )
            evidence.append(ReferenceInventory(party, 1, params.operation_id, targets=(item,), history="d" * 64))
        return answer.model_copy(update={"inventories": tuple(evidence), "epochs": ((params.installation, 1),)})

    monkeypatch.setattr(RemovalInspectionController, "inspect", current)
    with live_tab(w) as headers:
        for expected in ("clear", "unverified"):
            reply = w.client.post(PREVIEW, headers=headers, json=request(w))
            assert reply.is_success, reply.text
            assert reply.json()["removal"]["reference_status"] == expected
            assert bool(reply.json()["review"]) == (expected == "clear")
            assert item.key not in reply.text and str(item.lifetime) not in reply.text and "d" * 64 not in reply.text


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


@pytest.fixture
def accepting(monkeypatch, inspected, request):
    """Use the production handler with reversible in-memory transactions and a capable private peer."""
    from contextlib import asynccontextmanager

    from tests.test_event_preview import event_pair

    w = event_pair() if getattr(request, "param", "") == "events" else f.pair()
    store = w.plugins
    store.scopes = []
    store.removal_pid = 45
    store.rejected = False

    @asynccontextmanager
    async def session(org, operation, keys):
        assert str(org) == f.selected(w, "catalog")["organization_id"]
        yield store

    @asynccontextmanager
    async def transaction(org, operation, keys):
        before = deepcopy((store.tables, store.scopes, store.versions))
        try:
            yield await store.lock(str(org), {})
            if store.rejected:
                from maxitor.core.errors import ConflictError

                assert store.scopes and f.selected(w, "catalog")["state"] == "removing"
                raise ConflictError("stale_review")
        except BaseException:
            store.tables, store.scopes, store.versions = before
            raise

    async def append(entry):
        store.scopes.append(entry)

    store.removal_session = session
    store.removal_transaction = transaction
    store.removal_snapshot = store.transaction
    store.insert_removal_scope = append
    return w


@pytest.mark.parametrize("state", ["disabled", "enabled"])
def test_accept_removal_once_on_the_original_tab_without_deleting_rows(accepting, state):
    w = accepting
    target = f.selected(w, "catalog")
    target["state"] = state
    peer = deepcopy(f.selected(w, "catalog", "other"))
    with live_tab(w) as headers:
        valid = confirmation(w, headers)
        assert w.client.post(REMOVE, headers=headers, json=dict(valid, name="catalog ")).status_code == 409
        response = w.client.post(REMOVE, headers=headers, json=valid)
        assert response.status_code == 200 and response.json() == {"state": "removing"}, response.text
        assert target["state"] == "removing" and f.selected(w, "catalog", "other") == peer
        scope, = w.plugins.scopes
        assert str(scope.installation.id) == target["id"] and str(scope.plugin_version.id) == target["plugin_version_id"]
        assert scope.created_at == target["updated_at"]
        versions = [v for v in w.plugins.versions["organization_plugin_versions"] if v["id"] == target["id"]]
        assert [v["operation"] for v in versions].count("RemovePluginAction") == 1
        assert w.client.post(REMOVE, headers=headers, json=valid).status_code == 409
        assert len(w.plugins.scopes) == 1
        event, = (value for _, value in w.logger.lines if type(value).__name__ == "PluginRemovalStartedEvent")
        assert event.organization_id == target["organization_id"] and event.installation_id == target["id"]
        assert event.passport_id == "org.catalog" and event.occurred_at == scope.created_at.isoformat()
        started, = (v for v in versions if v["operation"] == "RemovePluginAction")
        assert event.account_id == started["author_id"]


def test_accept_removal_rolls_back_after_writing_scope_and_spends_the_review(accepting):
    w = accepting
    before = deepcopy(w.plugins.tables)
    with live_tab(w) as headers:
        valid = confirmation(w, headers)
        w.plugins.rejected = True
        assert w.client.post(REMOVE, headers=headers, json=valid).status_code == 409
        assert not w.plugins.scopes and w.plugins.tables == before
        w.plugins.rejected = False
        assert w.client.post(REMOVE, headers=headers, json=valid).status_code == 409
        assert w.client.post(REMOVE, headers=headers, json=confirmation(w, headers)).status_code == 200


def test_accept_removal_refuses_changed_layout_or_missing_worker_after_review(accepting, monkeypatch):
    w = accepting
    inspect = RemovalInspectionController.inspect
    with live_tab(w) as headers:
        for missing in (False, True):
            valid = confirmation(w, headers)

            async def changed(controller, params, missing=missing):
                answer = await inspect(controller, params)
                assert params.guard_pid == w.plugins.removal_pid
                return answer.model_copy(update={
                    "worker_ready": not missing,
                    "releases": (answer.releases[0].model_copy(update={"layout_digest": "d" * 64}),),
                })

            with monkeypatch.context() as patch:
                patch.setattr(RemovalInspectionController, "inspect", changed)
                assert w.client.post(REMOVE, headers=headers, json=valid).status_code == 409
            assert not w.plugins.scopes and f.selected(w, "catalog")["state"] == "enabled"
            assert w.client.post(REMOVE, headers=headers, json=valid).status_code == 409


def test_accept_removal_rechecks_a_dependency_added_since_the_preview(accepting):
    w = accepting
    with live_tab(w) as headers:
        valid = confirmation(w, headers)
        release = w.plugins.offer("org.tasks", "tasks", "Tasks", needs=("org.catalog",))
        dependency = dict(
            f.selected(w, "catalog"), id=str(uuid4()), plugin_id=w.plugins._version_of(release)["plugin_id"],
            plugin_version_id=release, state="installing",
        )
        w.plugins.tables["organization_plugin"].append(dependency)
        assert w.client.post(REMOVE, headers=headers, json=valid).status_code == 409
        dependency["state"] = "failed"
        assert w.client.post(REMOVE, headers=headers, json=valid).status_code == 409
        assert not w.plugins.scopes and f.selected(w, "catalog")["state"] == "enabled"


@pytest.mark.parametrize("accepting", ["events"], indirect=True)
def test_accept_removal_rechecks_pending_positions_then_closes_only_the_reviewed_recipient(accepting, monkeypatch):
    from maxitor.core.extension_api.delivery import PendingResult

    w = accepting
    notifications = []
    digest = "a" * 64
    before = w.plugins.clock

    async def pending(check):
        assert check.subscriber == "org.board"
        return PendingResult(
            blocked={"ItemAddedEvent": 2}, by_writer={"org.catalog": 2},
            in_flight={"org.catalog": 1}, boundary=99, digest=digest,
        )

    async def ended(organization, subscriber, since, grant):
        assert f.selected(w, "board")["state"] == "removing"
        notifications.append((str(organization), subscriber, since, grant))

    monkeypatch.setattr(w.intake, "pending", pending)
    monkeypatch.setattr(w.intake, "ended", ended)
    with live_tab(w) as headers:
        valid = confirmation(w, headers, "board")
        digest = "b" * 64
        assert w.client.post(REMOVE, headers=headers, json=valid).status_code == 409
        assert not w.plugins.scopes and not notifications and not w.plugins.intervals[0].ended_at
        result = w.client.post(REMOVE, headers=headers, json=confirmation(w, headers, "board"))
        assert result.status_code == 200, result.text
        target = f.selected(w, "board")
        assert notifications == [(target["organization_id"], "org.board", before, None)]
        assert w.plugins.intervals[0].ended_at == target["updated_at"] == w.plugins.scopes[0].created_at
        assert f.selected(w, "catalog")["state"] == "enabled"
