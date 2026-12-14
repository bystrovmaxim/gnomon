"""Tab bindings through the core HTTP adapter and their process-local authority."""

from datetime import UTC, datetime, timedelta

import pytest
from maxitor.core.presence.registry import PresenceRegistryController
from maxitor.core.tokens import SESSION_COOKIE, SessionTokensController

from tests.fakes import SECRET, World

BIND = "/api/v1/presence/bind"
ORIGIN = {"Origin": "http://localhost:3000"}
ORG = {"code": "acme"}


@pytest.fixture
def member() -> World:
    world = World()
    world.signed(world.sign_up())
    assert world.client.post("/api/v1/organizations", json={**ORG, "name": "Acme"}).status_code == 200
    return world


def test_each_frame_obtains_an_independent_binding(member: World) -> None:
    first = member.client.post(BIND, json=ORG, headers=ORIGIN)
    second = member.client.post(BIND, json=ORG, headers=ORIGIN)
    assert first.status_code == second.status_code == 200
    assert first.json().keys() == second.json().keys() == {"binding"}
    assert first.json()["binding"] != second.json()["binding"]
    claims = SessionTokensController(SECRET).read_session(member.client.cookies[SESSION_COOKIE])
    assert claims is not None
    organization = member.storage.tables["organization"][0]["id"]
    assert member.presence.matches(first.json()["binding"], organization, claims["sub"], claims["sid"])


def test_binding_requires_current_session(member: World) -> None:
    member.client.cookies.clear()
    assert member.client.post(BIND, json=ORG, headers=ORIGIN).status_code == 401
    account = member.storage.tables["account"][0]["id"]
    expired = SessionTokensController(SECRET).session(account, datetime.now(UTC) - timedelta(days=1))
    member.signed(expired)
    assert member.client.post(BIND, json=ORG, headers=ORIGIN).status_code == 401


def test_binding_requires_exactly_one_public_origin(member: World) -> None:
    for headers in ({}, {"Origin": "https://foreign.invalid"}, [("Origin", ORIGIN["Origin"])] * 2):
        answer = member.client.post(BIND, json=ORG, headers=headers)
        assert (answer.status_code, answer.json()) == (403, {"error": "untrusted_origin"})


def test_foreign_missing_and_blocked_membership_have_same_refusal(member: World) -> None:
    missing = member.client.post(BIND, json={"code": "missing"}, headers=ORIGIN)
    member.storage.tables['"user"'][0]["status"] = "blocked"
    blocked = member.client.post(BIND, json=ORG, headers=ORIGIN)
    member.signed(member.sign_up(email="boris@example.com", name="Boris"))
    stranger = member.client.post(BIND, json=ORG, headers=ORIGIN)
    for answer in (blocked, missing, stranger):
        assert (answer.status_code, answer.json()) == (404, {"error": "not_found"})


def test_binding_requires_same_organization_account_and_login() -> None:
    registry = PresenceRegistryController()
    binding = registry.issue("acme", "anna", "first")
    assert registry.matches(binding, "acme", "anna", "first")
    assert not registry.matches(binding, "other", "anna", "first")
    assert not registry.matches(binding, "acme", "boris", "first")
    assert not registry.matches(binding, "acme", "anna", "next")


def test_malformed_tampered_and_pre_restart_bindings_are_refused() -> None:
    registry = PresenceRegistryController()
    binding = registry.issue("acme", "anna", "first")
    changed = ("1" if binding[0] == "0" else "0") + binding[1:]
    for value in ("", "☃", binding + "0", changed):
        assert not registry.matches(value, "acme", "anna", "first")
    assert not PresenceRegistryController().matches(binding, "acme", "anna", "first")


def join(world, code="acme"):
    binding = world.client.post(BIND, json={"code": code}, headers=ORIGIN).json()["binding"]
    return binding


def attach(socket, binding):
    assert socket.receive_json() == {"type": "ready", "version": 1}
    socket.send_json({"type": "attach", "binding": binding, "version": 1})
    assert socket.receive_json()["type"] == "attached"


def view(socket, page="/", active=False, number=1):
    socket.send_json({"type": "view", "page": page, "view": number, "active": active})
    while True:
        message = socket.receive_json()
        if message["type"] != "roster_changed":
            return message


SOCKET = "/api/v1/organizations/acme/presence"


def test_socket_roster_and_unknown_motion(member: World) -> None:
    with member.client:
        binding = join(member)
        with member.client.websocket_connect(SOCKET, headers=ORIGIN) as sock:
            attach(sock, binding)
            roster = view(sock)
            assert roster["type"] == "snapshot" and roster["complete"] and roster["version"] == 1
            assert [(p["name"], p["away"], p["followers"]) for p in roster["people"]] == [("Anna", False, 0)]
            sock.send_json({"type": "pointer", "x": 123})
            while (answer := sock.receive_json())["type"] == "roster_changed":
                pass
            assert answer["type"] == "error"


def test_socket_refuses_guest_origin_membership_and_wrong_binding(member: World) -> None:
    from starlette.websockets import WebSocketDisconnect

    with member.client:
        for url, headers, code in [
            (SOCKET, {}, 4401),
            (SOCKET + "?binding=x", ORIGIN, 4401),
            (SOCKET.replace("acme", "missing"), ORIGIN, 4403),
        ]:
            with (
                member.client.websocket_connect(url, headers=headers) as socket,
                pytest.raises(WebSocketDisconnect) as error,
            ):
                socket.receive_json()
            assert error.value.code == code
        with member.client.websocket_connect(SOCKET, headers=ORIGIN) as socket:
            assert socket.receive_json()["type"] == "ready"
            socket.send_json({"type": "attach", "version": 1, "binding": "f" * 96})
            with pytest.raises(WebSocketDisconnect) as error:
                socket.receive_json()
            assert error.value.code == 4409
        member.client.cookies.clear()
        with (
            member.client.websocket_connect(SOCKET, headers=ORIGIN) as socket,
            pytest.raises(WebSocketDisconnect) as error,
        ):
            socket.receive_json()
        assert error.value.code == 4401


def test_pending_connection_counts_once_and_http_binding_survives_saturation(member: World) -> None:
    from starlette.websockets import WebSocketDisconnect

    member.presence.limit = 1
    with member.client:
        with member.client.websocket_connect(SOCKET, headers=ORIGIN) as first:
            assert first.receive_json()["type"] == "ready"
            binding = join(member)
            with (
                member.client.websocket_connect(SOCKET, headers=ORIGIN) as extra,
                pytest.raises(WebSocketDisconnect) as error,
            ):
                extra.receive_json()
            assert error.value.code == 4429
            assert member.client.get("/api/v1/organizations/acme").status_code == 200
        with member.client.websocket_connect(SOCKET, headers=ORIGIN) as new:
            attach(new, binding)
            assert view(new)["people"][0]["name"] == "Anna"


class RecordingSocket:
    def __init__(self):
        self.events = []
        self.closed = None

    def send(self, event):
        self.events.append(event)

    def send_volatile(self, kind, event):
        self.events.append(event)

    def close(self, code, reason):
        self.closed = code


@pytest.mark.asyncio
async def test_replacement_generation_survives_old_close_and_exact_grace_deadline() -> None:
    now = [0.0]
    registry = PresenceRegistryController(clock=lambda: now[0])
    binding = registry.issue("acme", "anna", "s")

    def attach_generation():
        socket = RecordingSocket()
        registry.admit(socket, "acme", "anna", "s", 120)
        assert registry.attach(socket, binding, "u", "Anna")
        registry.update(socket, "/", 1, False)
        return socket

    first = attach_generation()
    second = attach_generation()
    registry.disconnect(first)
    assert first.closed == 4410 and len(registry.channels) == 1
    assert registry.tabs[binding].socket is second
    registry.disconnect(second)
    assert registry.pages["acme", "/"].people["u"]["away"]
    deadline = registry.tabs[binding].until
    now[0] = 14.999
    registry.expire(binding, deadline)
    previous = registry.tabs[binding]
    third = attach_generation()
    assert registry.tabs[binding] is previous
    now[0] = 15
    registry.expire(binding, deadline)
    assert registry.tabs[binding].socket is third
    registry.disconnect(third)
    now[0] = 30
    fourth = attach_generation()
    assert registry.tabs[binding] is not previous
    registry.close(fourth, 4401, "session expired")
    assert not registry.channels and not registry.tabs and not registry.pages


@pytest.mark.asyncio
async def test_inactive_reconnect_and_navigation_never_take_selection() -> None:
    registry = PresenceRegistryController()
    first, second, returned = RecordingSocket(), RecordingSocket(), RecordingSocket()
    a, b = [registry.issue("org", "user", "s") for _ in range(2)]
    for socket, binding, page in [(first, a, "/a"), (second, b, "/b")]:
        registry.admit(socket, "org", "user", "s", 60)
        registry.attach(socket, binding, "u", "Anna")
        registry.update(socket, page, 1, registry.activity_order())
    # The earlier activity on a slow page finishes after the new tab's explicit input.
    registry.update(first, "/c", 2, 1)
    assert not registry.pages["org", "/c"].people
    registry.disconnect(second)
    assert registry.pages["org", "/c"].people["u"]["away"] is False
    registry.admit(returned, "org", "user", "s", 60)
    registry.attach(returned, b, "u", "Anna")
    registry.update(returned, "/b", 1, False)
    assert registry.selected["org", "user"] == a
    registry.update(returned, "/b", 1, registry.activity_order())
    assert registry.selected["org", "user"] == b
    registry.revoke_session("s")
    assert not registry.tabs and not registry.channels


def test_snapshot_chunks_and_delta_contain_only_public_fields() -> None:
    from unittest.mock import Mock

    from maxitor.core.presence.live import Channel, Page

    page, socket = Page(), RecordingSocket()
    channel = Channel("o", "a", "s", Mock(), Mock())
    for i in range(65):
        page.publish(str(i), {"id": str(i), "name": str(i), "away": False, "followers": 0})
    page.deliver(socket, channel)
    assert [(p["chunk"], len(p["people"]), p["complete"]) for p in socket.events] == [
        (0, 32, False),
        (1, 32, False),
        (2, 1, True),
    ]
    assert {p["revision"] for p in socket.events} == {65}
    page.publish("0", None)
    page.deliver(socket, channel)
    assert socket.events[-1] == {
        "type": "delta",
        "version": 1,
        "view": 0,
        "revision": 66,
        "chunk": 0,
        "complete": True,
        "people": [],
        "removed": ["0"],
    }


def test_socket_discards_revoked_grants_and_signout(member: World) -> None:
    from starlette.websockets import WebSocketDisconnect

    with member.client, member.client.websocket_connect(SOCKET, headers=ORIGIN) as socket:
        attach(socket, join(member))
        assert view(socket, "/core/settings/users")["people"]
        member.storage.tables['"user"'][0]["is_admin"] = False
        assert view(socket, "/core/settings/users", number=2)["people"] == []
        assert member.client.post("/api/v1/sign-out", json={}).status_code == 200
        with pytest.raises(WebSocketDisconnect) as error:
            while True:
                socket.receive_json()
        assert error.value.code == 4401


def test_expired_cookie_refuses_websocket_before_admission(member: World) -> None:
    from starlette.websockets import WebSocketDisconnect

    account = member.storage.tables["account"][0]["id"]
    member.signed(SessionTokensController(SECRET).session(account, datetime.now(UTC) - timedelta(days=1)))
    with member.client.websocket_connect(SOCKET, headers=ORIGIN) as socket, pytest.raises(WebSocketDisconnect) as error:
        socket.receive_json()
    assert error.value.code == 4401 and not member.presence.channels


def test_two_independent_people_never_exchange_motion(member: World) -> None:
    from maxitor.core.tokens import SESSION_COOKIE

    anna = member.client.cookies[SESSION_COOKIE]
    boris = member.sign_up(email="boris@example.org", name="Boris")
    invitation = member.client.post(
        "/api/v1/organizations/invitations", json={**ORG, "email": "boris@example.org", "is_admin": False}
    )
    member.signed(boris)
    assert member.client.post(
        "/api/v1/invitations/accept", json={"invitation_id": invitation.json()["invitation"]["id"]}
    ).is_success
    with member.client, member.client.websocket_connect(SOCKET, headers=ORIGIN) as viewer:
        attach(viewer, join(member))
        assert view(viewer)["people"][0]["name"] == "Boris"
        member.signed(anna)
        with member.client.websocket_connect(SOCKET, headers=ORIGIN) as sender:
            attach(sender, join(member))
            assert {p["name"] for p in view(sender)["people"]} == {"Anna", "Boris"}
            sender.send_json({"type": "pointer", "x": 8, "y": 16})
            while (answer := sender.receive_json())["type"] == "roster_changed":
                pass
            assert answer["type"] == "error"
            # An ordered read after the sender's refusal is the receiving socket's barrier.
            assert {p["name"] for p in view(viewer, number=2)["people"]} == {"Anna", "Boris"}


def test_quiet_socket_closes_at_its_original_cookie_expiry(member: World) -> None:
    from maxitor.core.tokens import SESSION_LIFETIME
    from starlette.websockets import WebSocketDisconnect

    account = member.storage.tables["account"][0]["id"]
    issued = datetime.now(UTC) - SESSION_LIFETIME + timedelta(seconds=2)
    member.signed(SessionTokensController(SECRET).session(account, issued))
    with member.client, member.client.websocket_connect(SOCKET, headers=ORIGIN) as socket:
        attach(socket, join(member))
        with pytest.raises(WebSocketDisconnect) as error:
            socket.receive_json()
        assert error.value.code == 4401
        assert not member.presence.channels


def test_large_roster_continues_without_filling_ordered_queue() -> None:
    from unittest.mock import Mock

    from maxitor.core.presence.live import Channel, Page

    page, socket = Page(), RecordingSocket()
    channel = Channel("o", "a", "s", Mock(), Mock())
    for i in range(2049):
        page.publish(str(i), {"id": str(i)})
    page.deliver(socket, channel)
    assert len(socket.events) == 32 and socket.events[-1]["more"]
    page.deliver(socket, channel)
    page.deliver(socket, channel)
    assert [m["chunk"] for m in socket.events] == list(range(65))
    assert socket.events[-1]["complete"] and sum(len(m["people"]) for m in socket.events) == 2049
