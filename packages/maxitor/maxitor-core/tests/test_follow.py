"""The followed person, the specific follower tab and the current recipient's rights."""

import json
from base64 import b64encode

import pytest
from maxitor.core.errors import NotAllowedError
from maxitor.core.presence.previews import PREVIEWS
from maxitor.core.presence.registry import PresenceRegistryController

from tests.fakes import World
from tests.test_presence import ORIGIN, SOCKET, RecordingSocket, attach, join


@pytest.mark.asyncio
async def test_follow_notifies_the_selected_tab_once_per_new_connection() -> None:
    registry = PresenceRegistryController()

    def connect(account, name):
        binding = registry.issue("org", account, "session")
        socket = RecordingSocket()
        registry.admit(socket, "org", account, "session", 120)
        registry.attach(socket, binding, account, name)
        registry.update(socket, "/", 1, registry.activity_order())
        return socket

    def notices(socket):
        return [event["name"] for event in socket.events if event["type"] == "follower_joined"]

    other_tab = connect("a", "Anna")
    anna = connect("a", "Anna")
    boris = connect("b", "Boris")
    carol = connect("c", "Carol")
    registry.command(boris, "a", 0, "join")
    registry.command(boris, "a", 0, "join")
    registry.command(carol, "a", 0, "stale")
    assert notices(anna) == ["Boris"]
    assert next(event for event in anna.events if event["type"] == "follower_joined") == {
        "type": "follower_joined", "name": "Boris", "person": "b",
    }
    registry.command(carol, "a", 1, "join")
    registry.command(boris, None, 2, "leave")
    registry.command(boris, "a", 3, "rejoin")
    assert notices(anna) == ["Boris", "Carol", "Boris"]
    assert not any(notices(socket) for socket in [other_tab, boris, carol])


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


@pytest.mark.parametrize("label", ["Password", "PIN", "One-time code", "Код входа", "API key"])
def test_preview_rejects_private_controls(label) -> None:
    with pytest.raises(ValueError, match="Private field"):
        PREVIEWS.validate_python({"one": {
            "kind": "dialog", "title": "Entry", "actions": [],
            "fields": [{"kind": "text", "label": label, "value": "hidden-fixture"}],
        }})


def test_active_dialog_input_shares_only_a_bounded_text_offset():
    field = {"label": "Package URL", "kind": "text", "value": "pkg:github/", "focusScroll": [61, 0]}
    form = {"kind": "fields", "title": "Plugin settings", "actions": [], "fields": [field]}
    assert PREVIEWS.validate_python({"one": form})["one"].model_dump(exclude_none=True, by_alias=True) == form
    for invalid in [
        {"fields": [field, field]},
        {"kind": "dialog"},
        {"fields": [{**field, "kind": "checkbox"}]},
        {"fields": [{**field, "label": "Password"}]},
        *({"fields": [{**field, "focusScroll": offset}]} for offset in (
            [], [0], [0, 1, 2], ["61", 0], [0, float("inf")], [0, 1_000_001],
        )),
    ]:
        with pytest.raises(ValueError):
            PREVIEWS.validate_python({"one": {**form, **invalid}})


def window_preview():
    return {
        "version": 1,
        "boxes": [
            {"kind": "dialog", "title": "Create", "rect": [17.5, 42, 460, 320], "paint": 0, "scrim": True},
            {"kind": "field", "field": 0, "parent": 0, "rect": [20, 12, 410, 220], "scroll": [0, 73]},
            {"kind": "menu", "title": "Options", "rect": [20, 90, 130, 76]},
            {"kind": "button", "text": "Insert", "parent": 2, "rect": [16, 12, 60, 32]},
        ],
        "paints": [{"backgroundColor": "rgb(255, 255, 255)", "padding": "8px 12px"}],
    }


@pytest.mark.parametrize("key,value", [
    ("version", 2),
    ("paints", [{"backgroundImage": "url(https://example.test)"}]),
    ("paints", [{"color": "var(--private)"}]),
    ("paints", [{"padding": "0;position:fixed"}]),
    ("paints", [{"fontFamily": "url(/private)"}]),
    ("paints", [{}] * 65),
    ("boxes", [{"kind": "dialog", "rect": [0, 0, 24, 24]}] * 13),
    ("boxes", [{"kind": "dialog", "rect": [0, 0, 24, 24], "html": "<form>"}]),
])
def test_window_preview_rejects_unsafe_appearance_and_excess_size(key, value) -> None:
    layout = {**window_preview(), key: value}
    with pytest.raises(ValueError):
        PREVIEWS.validate_python({"one": {"kind": "dialog", "title": "Create", "actions": [],
                                        "fields": [{"kind": "text", "label": "Name", "value": ""}], "layout": layout}})


@pytest.mark.parametrize("patch", [
    {"field": 1}, {"parent": 1}, {"paint": 1}, {"kind": "iframe"}, {"text": "private field"},
    {"title": "Password"}, {"rect": [0, 0, -1, 50]}, {"rect": [0, 0, float("inf"), 0]},
    {"scroll": [1]}, {"onclick": "send()"},
])
def test_window_preview_rejects_invalid_controls_and_coordinates(patch) -> None:
    layout = window_preview()
    layout["boxes"][1].update(patch)
    with pytest.raises(ValueError):
        PREVIEWS.validate_python({"one": {"kind": "dialog", "title": "Create", "actions": [],
                                        "fields": [{"kind": "text", "label": "Name", "value": ""}], "layout": layout}})


def preview_frames(value):
    data = b64encode(json.dumps(value, ensure_ascii=False).encode()).decode()
    for offset in range(0, len(data), 3200):
        yield {"type": "preview", "view": 1, "part": offset // 3200, "data": data[offset:offset + 3200],
               "complete": offset + 3200 >= len(data)}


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
                cameras = {
                    "a": {
                        "x": 18, "y": -42, "zoom": 1.5, "viewport": {"width": 390, "height": 680},
                        "origin": {"x": 168, "y": 403},
                    },
                    "b": {"x": 50, "y": 100, "zoom": 2},
                }
                assert report(lead, cameras=cameras)["share_camera"]
                assert report(follower)["cameras"] == cameras
                form = {"one": {"kind": "dialog", "title": "Create", "actions": ["Save"],
                                "fields": [{"kind": "textarea", "label": "Description", "value": "Я😀" * 5000}]}}
                # The old control-only shape still passes without inserting a layout.
                assert PREVIEWS.validate_python(form)["one"].model_dump(exclude_none=True) == form["one"]
                form["one"]["layout"] = window_preview()
                frames = list(preview_frames(form))
                for frame in frames[:-1]:
                    lead.send_json(frame)
                report(lead)
                assert report(follower)["previews"] == {}
                lead.send_json(frames[-1])
                report(lead)
                assert report(follower)["previews"] == form
                for frame in preview_frames({}):
                    follower.send_json(frame)
                assert report(follower)["previews"] == form
                for frame in preview_frames({"b": form["one"]}):
                    lead.send_json(frame)
                report(lead)
                assert report(follower)["previews"] == {}
                for frame in preview_frames({"one": {**form["one"], "anchor": "users:missing"}}):
                    lead.send_json(frame)
                report(lead)
                assert report(follower)["previews"] == {}
                for frame in frames:
                    lead.send_json(frame)
                report(lead)
                with w.client.websocket_connect(SOCKET, headers=ORIGIN) as independent:
                    attach(independent, join(w))
                    separate = report(independent)
                    assert separate["cameras"] == separate["previews"] == {}
                report(lead, "/core/settings/users", "tab=private", cameras=cameras)
                paused = report(follower)
                assert paused["cameras"] == paused["previews"] == {}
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
