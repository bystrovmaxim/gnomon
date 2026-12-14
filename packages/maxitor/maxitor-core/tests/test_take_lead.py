"""Leadership changes as one group transition, scoped to the initiating follower tab."""

import pytest
from maxitor.core.errors import NotAllowedError
from maxitor.core.presence.registry import PresenceRegistryController

from tests.test_presence import RecordingSocket


@pytest.fixture
async def group():
    now = [10.0]
    registry = PresenceRegistryController(clock=lambda: now[0])

    def add(account):
        socket = RecordingSocket()
        binding = registry.issue("org", account, "session")
        registry.admit(socket, "org", account, "session", 120)
        registry.attach(socket, binding, account, account)
        registry.update(socket, "/", 1, registry.activity_order())
        registry.tabs[binding].draft_recovery = True
        return socket, binding

    a, b, c = [add(name) for name in ("Anna", "Boris", "Cora")]
    registry.command(b[0], "Cora", 0, "join-b")
    registry.command(a[0], "Boris", 1, "join-a")
    return registry, now, add, a, b, c


@pytest.mark.asyncio
async def test_chain_transfer_changes_one_revision_and_only_participating_tabs(group):
    r, _, add, (a, ab), (_, bb), (_, cb) = group
    _, independent = add("Anna")
    observer, ob = add("Observer")
    outsider_events = list(observer.events)
    r.take_lead(a, 2, "take-a")
    forest = r.forests["org"]
    assert forest.revision == 3
    assert forest.incoming == {"Anna": {"Boris", "Cora"}}
    assert r.selected["org", "Anna"] == ab
    assert r.leader_view(bb)[1] == r.leader_view(cb)[1] == ab
    assert r.tabs[cb].handover_revision == 3
    assert r.tabs[bb].handover_revision == 0
    for account, binding in [("Cora", cb), ("Boris", bb)]:
        with pytest.raises(NotAllowedError, match="following_read_only"):
            r.require_write("org", account, "session", binding, r.write_versions[binding])
    with pytest.raises(NotAllowedError, match="stale_tab_revision"):
        r.require_write("org", "Anna", "session", ab, 0)
    r.require_write("org", "Anna", "session", ab, r.write_versions[ab])
    r.require_write("org", "Anna", "session", independent, 0)
    assert not r.tabs[ob].handover_revision
    assert not any(e.get("type") == "following_changed" for e in observer.events[len(outsider_events):])


@pytest.mark.asyncio
async def test_competing_and_replayed_requests_and_exact_deadline(group):
    r, now, _, (a, ab), (b, bb), (c, cb) = group
    r.take_lead(a, 2, "first")
    ack = a.events[-1]
    r.take_lead(b, 2, "race")
    assert b.events[-1]["status"] == "stale"
    r.take_lead(a, 2, "first")
    assert a.events[-1] == ack
    now[0] = 12.999
    r.take_lead(c, 3, "early")
    assert c.events[-1]["status"] == "cooldown"
    assert 0 < r.cooldown_ms(bb) <= 2
    now[0] = 13
    r.take_lead(c, 3, "on-time")
    assert c.events[-1]["status"] == "ok"
    assert r.leader_view(ab)[1] == cb and r.tabs[ab].handover_revision == 4
    r.take_lead(a, 2, "first")
    assert a.events[-1] == ack and r.forests["org"].revision == 4


@pytest.mark.asyncio
async def test_nonmembers_independent_tabs_and_legacy_leader_cannot_force_a_transfer(group):
    r, _, add, (a, _), _, (_, cb) = group
    for socket in (add("outsider")[0], add("Anna")[0]):
        r.take_lead(socket, 2, "take")
        assert socket.events[-1]["status"] == "unavailable"
    r.tabs[cb].draft_recovery = False
    r.take_lead(a, 2, "legacy")
    assert a.events[-1]["status"] == "unavailable"
    assert r.forests["org"].revision == 2
