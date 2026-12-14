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
