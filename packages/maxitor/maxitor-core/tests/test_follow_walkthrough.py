"""The tutorial exercises the real presence and Users routes with a local Notes responder."""

from contextlib import ExitStack

import httpx
import pytest
from maxitor.core.plugins.plugin_tokens import PluginTokensController

from tests.fakes import World
from tests.test_follow import report, result
from tests.test_frame_tree import ITEM, ITEM_NOTES, ROOT
from tests.test_presence import ORIGIN, SOCKET, attach, join

NOTES = "io.github.bystrovmaxim.notes"
DRAFT = "/notes/items/ledger"
USERS = "/core/settings/users"


@pytest.fixture
def organization(monkeypatch: pytest.MonkeyPatch):
    w = World()
    anna = w.sign_up()
    w.signed(anna)
    assert w.client.post("/api/v1/organizations", json={"code": "acme", "name": "Acme"}).is_success
    version = w.plugins.offer(NOTES, "notes", "Notes", nodes=(ROOT, ITEM, ITEM_NOTES))
    assert w.client.post("/api/v1/plugins/install", json={"code": "acme", "passport_id": NOTES}).is_success
    w.plugins.set_state(w.storage.tables["organization"][0]["id"], NOTES, "enabled")
    w.plugins.tables["plugin_process"].append({"version_id": version, "kind": "backend", "address": "http://notes.test"})
    signer = PluginTokensController(w.gateway_key)
    contract = {"version": 1}

    async def notes(_client, request, **_kwargs):
        assert request.url.host == "notes.test" and request.method == "GET"
        claims = signer.read(request.headers["authorization"].removeprefix("Bearer "))
        assert claims and claims["aud"] == NOTES and claims["org"] == "acme"
        if request.url.path == "/p/notes/api/acme/lists/list_items":
            return httpx.Response(200, json={"entries": [{"key": "ledger"}], "next": None})
        if request.url.path == "/p/notes/api/acme/follow-anchor":
            assert request.url.params["page"] == "/items/ledger"
            if request.url.params["anchor"] == "revision:0":
                return httpx.Response(404)
            return httpx.Response(200, json={"readable": request.url.params["anchor"] == "revision:1"})
        assert request.url.path == "/p/notes/api/acme/follow-contract"
        return httpx.Response(200, json=contract)

    monkeypatch.setattr(httpx.AsyncClient, "send", notes)
    invitation = w.client.post(
        "/api/v1/organizations/invitations", json={"code": "acme", "email": "boris@example.org", "is_admin": True}
    ).json()["invitation"]
    boris = w.sign_up(email="boris@example.org", name="Boris")
    w.signed(boris)
    assert w.client.post("/api/v1/invitations/accept", json={"invitation_id": invitation["id"]}).is_success
    with w.client, ExitStack() as stack:

        def connect(token):
            w.signed(token)
            socket = stack.enter_context(w.client.websocket_connect(SOCKET, headers=ORIGIN))
            binding = join(w)
            attach(socket, binding)
            return socket, binding

        leader, _ = connect(anna)
        follower, watching = connect(boris)
        independent, editing = connect(boris)
        target = report(leader, DRAFT, active=True)["self"]
        state = report(follower, DRAFT)
        follower.send_json({"type": "follow", "target": target, "revision": state["revision"], "request_id": "visit"})
        assert result(follower)["status"] == "ok"
        yield w, leader, follower, watching, independent, editing, contract


def test_follow_from_notes_to_users_only_locks_the_watching_tab(organization) -> None:
    w, leader, follower, watching, independent, editing, _ = organization
    initial = report(follower, DRAFT)
    assert initial["destination"] == [DRAFT, ""] and not initial["blocked"]
    report(leader, USERS, active=True)
    assert report(follower, DRAFT)["destination"] == [USERS, ""]
    shared = report(follower, USERS)
    own = report(independent, USERS)
    assert shared["leader"] and not own["leader"] and not own["destination"]
    assert shared["self"] == own["self"]

    def change_title(binding, state):
        return w.client.post(
            "/api/v1/organizations/users/job-title",
            json={"code": "acme", "user_id": shared["self"], "job_title": "Editor"},
            headers={"x-maxitor-tab": binding, "x-maxitor-tab-revision": str(state["mode_revision"])},
        )

    refused = change_title(watching, shared)
    assert refused.status_code == 403 and refused.json() == {"error": "following_read_only"}
    people = w.client.get("/api/v1/organizations/acme/users").json()["users"]
    assert next(user["job_title"] for user in people if user["id"] == shared["self"]) is None
    accepted = change_title(editing, own)
    assert accepted.status_code == 200 and accepted.json()["user"]["job_title"] == "Editor"
    assert change_title(watching, shared).json() == {"error": "following_read_only"}
    report(leader, DRAFT, active=True)
    assert report(follower, USERS)["destination"] == [DRAFT, ""]
    assert report(independent, USERS)["destination"] is None


def test_an_unverified_record_stays_hidden_while_the_page_and_other_records_work(organization) -> None:
    _, leader, follower, _, _, _, _ = organization
    for key in ("revision:1", "revision:0", "revision:2", "revision:1"):
        card = {"one": {"kind": "card", "anchor": key}}
        report(leader, DRAFT, cards=card)
        state = report(follower, DRAFT)
        assert state["destination"] == [DRAFT, ""] and not state["blocked"]
        assert state["cards"] == (card if key == "revision:1" else {})


@pytest.mark.parametrize("invalid", [True, 1.0, "1", 2])
def test_an_unsupported_plugin_contract_keeps_the_last_granted_page(organization, invalid) -> None:
    _, leader, follower, _, _, _, contract = organization
    report(leader, USERS, active=True)
    assert report(follower, USERS)["destination"] == [USERS, ""]
    contract["version"] = invalid
    report(leader, DRAFT, active=True)
    paused = report(follower, USERS)
    assert paused["blocked"] and paused["destination"] == [USERS, ""] and "ledger" not in str(paused)
    contract["version"] = 1
    assert report(follower, USERS)["destination"] == [DRAFT, ""]
