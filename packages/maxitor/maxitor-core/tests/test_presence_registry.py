"""Exercise the tab registry and chunked page rosters without an HTTP adapter."""

import pytest
from maxitor.core.presence.registry import PresenceRegistryController

from tests.test_presence import RecordingSocket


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
