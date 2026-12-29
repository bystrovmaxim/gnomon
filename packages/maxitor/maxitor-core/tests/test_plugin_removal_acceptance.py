"""Check the permanent removal request against reversible registry and queue state."""

from copy import deepcopy
from uuid import uuid4

import pytest
from maxitor.core.plugins.removal_inspection_controller import RemovalInspectionController

from tests import optional_fixture as f
from tests.removal_admission_fixtures import confirmation, live_tab
from tests.removal_admission_fixtures import inspected as inspected

REMOVE = "/api/v1/plugins/remove"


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
