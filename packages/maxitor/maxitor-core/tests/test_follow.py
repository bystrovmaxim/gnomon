"""The followed person, the specific follower tab and the current recipient's rights."""

import pytest
from maxitor.core.errors import NotAllowedError
from maxitor.core.presence.registry import PresenceRegistryController

from tests.fakes import World
from tests.test_presence import ORIGIN, SOCKET, RecordingSocket, attach, join


@pytest.mark.asyncio
async def test_chain_cycle_duplicate_transfer_stop_and_root_expiry() -> None:
    now = [0.0]
    r = PresenceRegistryController(clock=lambda: now[0])

    def add(user):
        binding, sock = r.issue("org", user, "s"), RecordingSocket()
        r.admit(sock, "org", user, "s", 120)
        r.attach(sock, binding, user, user)
        r.update(sock, "/", 1, r.activity_order())
        return binding, sock

    a, alice = add("a")
    b, bob = add("b")
    c, carol = add("c")
    b2, other = add("b")
    r.command(bob, "a", 0, "b-to-a")
    r.command(bob, "a", 0, "b-to-a")
    assert r.leader_view(b)[1] == a and r.leader_view(b2)[1] is None
    with pytest.raises(NotAllowedError, match="following_read_only"):
        r.require_write("org", "b", "s", b, 0)
    r.require_write("org", "b", "s", b2, 0)
    r.command(carol, "b", 1, "c-to-b")
    assert r.leader_view(c)[1] == a
    r.command(alice, "c", 2, "cycle")
    assert alice.events[-1]["status"] == "cycle"
    r.command(alice, "a", 2, "self")
    assert alice.events[-1]["status"] == "cycle"
    r.command(carol, None, 1, "late")
    assert carol.events[-1]["status"] == "stale"
    r.command(other, "a", 2, "transfer")
    assert r.leader_view(b)[1] is None and r.leader_view(b2)[1] == a
    r.require_write("org", "b", "s", b, r.write_versions[b])
    r.command(other, None, r.leader_view(b2)[0], "stop")
    assert r.leader_view(c)[1] == b2
    r.command(other, "a", r.leader_view(b2)[0], "again")
    r.disconnect(alice)
    now[0] = 14.999
    r.expire(a, 15)
    assert r.leader_view(c)[1] == a
    replacement = RecordingSocket()
    r.admit(replacement, "org", "a", "s", 120)
    assert r.attach(replacement, a, "a", "Alice")
    r.disconnect(alice)
    r.expire(a, 15)
    assert r.leader_view(c)[1] == a
    r.disconnect(replacement)
    now[0] += 15
    r.expire(a, r.tabs[a].until)
    assert r.leader_view(c)[1] is None and r.leader_view(b2)[1] is None


def test_private_section_keeps_view_and_guard_then_resumes_history() -> None:
    w = World()
    anna = w.sign_up()
    w.signed(anna)
    assert w.client.post("/api/v1/organizations", json={"code": "acme", "name": "Acme"}).is_success
    boris = w.sign_up(email="boris@example.org", name="Boris")
    invitation = w.client.post(
        "/api/v1/organizations/invitations", json={"code": "acme", "email": "boris@example.org", "is_admin": False}
    )
    w.signed(boris)
    assert w.client.post(
        "/api/v1/invitations/accept", json={"invitation_id": invitation.json()["invitation"]["id"]}
    ).is_success
    with w.client:
        w.signed(anna)
        with w.client.websocket_connect(SOCKET, headers=ORIGIN) as lead:
            attach(lead, join(w))
            target = report(lead)["self"]
            w.signed(boris)
            with w.client.websocket_connect(SOCKET, headers=ORIGIN) as follower:
                binding = join(w)
                attach(follower, binding)
                revision = report(follower)["revision"]
                follower.send_json({"type": "follow", "target": target, "revision": revision, "request_id": "001"})
                assert result(follower)["status"] == "ok"
                assert report(follower)["destination"] == ["/", ""]
                cameras = {"a": {"x": 18, "y": -42, "zoom": 1.5}, "b": {"x": 50, "y": 100, "zoom": 2}}
                assert report(lead, cameras=cameras)["share_camera"]
                assert report(follower)["cameras"] == cameras
                with w.client.websocket_connect(SOCKET, headers=ORIGIN) as independent:
                    attach(independent, join(w))
                    assert report(independent)["cameras"] == {}
                report(lead, "/core/settings/users", "tab=private", cameras=cameras)
                paused = report(follower)
                assert paused["cameras"] == {}
                assert paused["blocked"] and paused["destination"] == ["/", ""]
                assert "private" not in str(paused) and "settings" not in str(paused)
                headers = {"x-maxitor-tab": binding, "x-maxitor-tab-revision": str(paused["mode_revision"])}
                before = len(w.mail.letters), len(w.storage.tables["invitation"])
                payload = {"code": "acme", "email": "new@example.org", "is_admin": False}
                path = "/api/v1/organizations/invitations"
                assert w.client.post(path, json=payload, headers=headers).json() == {"error": "following_read_only"}
                assert w.client.post(path, json=payload, headers={"x-maxitor-tab": ""}).status_code == 403
                assert (len(w.mail.letters), len(w.storage.tables["invitation"])) == before
                query = "at=2026-12-01&mode=side_by_side&from=2026-11-01"
                report(lead, "/", query + "&edit=private-draft&methods=secret")
                resumed = report(follower)
                assert not resumed["blocked"] and resumed["destination"] == ["/", query]
                follower.send_json(
                    {"type": "follow", "target": None, "revision": resumed["revision"], "request_id": "002"}
                )
                assert result(follower)["status"] == "ok"
                assert w.client.post(path, json=payload, headers=headers).json() == {"error": "stale_tab_revision"}
                headers["x-maxitor-tab-revision"] = str(report(follower)["mode_revision"])
                assert w.client.post(path, json=payload, headers=headers).is_success


def report(ws, page="/", query="", **extra):
    ws.send_json({"type": "view", "view": 1, "page": page, "query": query, "collaboration": True, **extra})
    while (m := ws.receive_json())["type"] != "follow_state":
        pass
    return m


def result(ws):
    while (m := ws.receive_json())["type"] != "follow_result":
        pass
    return m


def test_two_followers_receive_separate_grants_and_role_revocation_rechecks_retained_page() -> None:
    from contextlib import ExitStack

    w = World()
    leader = w.sign_up()
    w.signed(leader)
    assert w.client.post("/api/v1/organizations", json={"code": "acme", "name": "Acme"}).is_success
    with w.client, ExitStack() as opened:

        def connect(token, binding=None):
            w.signed(token)
            binding = binding or join(w)
            ws = opened.enter_context(w.client.websocket_connect(SOCKET, headers=ORIGIN))
            attach(ws, binding)
            return ws, binding

        lead, _ = connect(leader)
        target = report(lead)["self"]
        peers = []
        for name, admin in (("Ann", True), ("Ben", False)):
            email = name.lower() + "@example.org"
            w.signed(leader)
            invitation = w.client.post(
                "/api/v1/organizations/invitations", json={"code": "acme", "email": email, "is_admin": admin}
            ).json()["invitation"]
            token = w.sign_up(email=email, name=name)
            w.signed(token)
            assert w.client.post("/api/v1/invitations/accept", json={"invitation_id": invitation["id"]}).is_success
            ws, binding = connect(token)
            state = report(ws)
            ws.send_json({"type": "follow", "target": target, "revision": state["revision"], "request_id": "start"})
            assert result(ws)["status"] == "ok"
            peers.append((ws, binding, token, state["self"]))
        admin_ws, binding, token, person = peers[0]
        protected = "/core/settings/users"
        report(lead, protected)
        assert report(admin_ws)["destination"] == [protected, ""]
        report(admin_ws, protected)
        assert report(peers[1][0])["blocked"]
        w.signed(leader)
        assert w.client.post(
            "/api/v1/organizations/users/administrator", json={"code": "acme", "user_id": person, "is_admin": False}
        ).is_success
        restored, _ = connect(token, binding)
        paused = report(restored, protected)
        assert paused["blocked"] and paused["destination"] == ["/", ""] and paused["leader"]
        assert protected not in str(paused)
        report(lead)
        assert not report(restored)["blocked"]
