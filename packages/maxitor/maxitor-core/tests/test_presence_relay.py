"""Pointer grants belong to a tab in one connected component and on one authorized view."""

from contextlib import ExitStack
from time import sleep
from unittest.mock import AsyncMock

import pytest
from maxitor.core.presence.pointers import Position, Sample
from maxitor.core.presence.registry import PresenceRegistryController
from pydantic import ValidationError

from tests.fakes import World
from tests.test_follow import report, result
from tests.test_presence import ORIGIN, SOCKET, RecordingSocket, attach, join


class PausedWriter(RecordingSocket):
    def __init__(self):
        super().__init__()
        self.volatile = {}

    def send_volatile(self, kind, event):
        self.volatile[kind] = event


@pytest.mark.asyncio
async def test_private_components_split_and_replace_buffered_positions():
    registry = PresenceRegistryController()
    tabs = {}

    def add(label, person, org="org"):
        binding, socket = registry.issue(org, person, "login"), PausedWriter()
        registry.admit(socket, org, person, "login", 60)
        registry.attach(socket, binding, person, person)
        registry.update(socket, "/", 1, registry.activity_order())
        tabs[label] = binding, socket

    for name in "ABCDEFG":
        add(name, name)
    add("A2", "A")
    add("C2", "C")
    add("other", "B", "other-org")
    for index, (source, target) in enumerate([("A", "B"), ("B", "C"), ("D", "C"), ("E", "F")]):
        registry.command(tabs[source][1], target, index, str(index))
    registry.update(tabs["C"][1], "/", 1, registry.activity_order())
    relay = registry.pointers

    def join_views():
        for binding, sock in tabs.values():
            if scope := registry.pointer_scope(binding):
                person = registry.tabs[binding].person
                relay.subscribe(binding, sock, person, person, scope, 1)

    def send_all(sequence):
        for binding, _sock in tabs.values():
            sub = relay.tabs.get(binding)
            if sub:
                assert relay.begin(binding, sub.epoch, 1, sequence) is sub
                relay.publish(
                    Sample(
                        sub, sequence, registry.clock(), Position(pane="one", anchor="item", x=sequence / 10, y=0), None
                    )
                )
        for scope in list(relay.rooms):
            relay.drain(scope)

    def expect_groups(*groups):
        for name, (_, sock) in tabs.items():
            event = sock.volatile.get("pointers", {})
            received = {r["id"] for r in event.get("rows", []) if r["point"]}
            group = next((g for g in groups if name in g), set())
            assert received == set(group) - {name}, name

    join_views()
    send_all(1)
    expect_groups(set("ABCD"), set("EF"))
    assert len(registry.pages["org", "/"].people) == 7
    old = relay.tabs[tabs["B"][0]]
    registry.command(tabs["B"][1], None, 4, "split")
    for name in "ABCD":
        assert tabs[name][1].volatile["pointers"]["type"] == "pointer_reset"
    relay.publish(Sample(old, 1, registry.clock(), Position(pane="one", anchor="old", x=0, y=0), None))
    assert relay.begin(old.binding, old.epoch, 1, 5) is None
    join_views()
    send_all(2)
    expect_groups(set("AB"), set("CD"), set("EF"))
    # Switching the root's selected tab retires even its already queued batch.
    registry.update(tabs["C2"][1], "/", 1, registry.activity_order())
    assert tabs["C"][1].volatile["pointers"]["type"] == "pointer_reset"
    assert registry.pointer_scope(tabs["C"][0]) is None
    assert registry.pointer_scope(tabs["C2"][0]) == registry.pointer_scope(tabs["D"][0])


def test_live_stationary_pointer_renews_and_a_stale_report_expires():
    import asyncio

    async def run():
        registry = PresenceRegistryController(clock=lambda: now[0])
        r = registry.pointers
        scope = ("org", "lead", "/", "")
        viewer = PausedWriter()
        for name, sock in [("lead", PausedWriter()), ("viewer", viewer)]:
            r.subscribe(name, sock, name, name, scope, 1)
        sender = r.tabs["lead"]
        point = Position(pane="one", anchor="row", x=0.1, y=1)

        def move(seq, position):
            r.begin("lead", sender.epoch, 1, seq)
            r.publish(Sample(sender, seq, now[0], position, None))

        move(1, point)
        now[0] = 0.1
        move(2, point)
        r.drain(scope)
        assert viewer.volatile.pop("pointers")["rows"][0]["seq"] == 1
        for seq in (3, 4, 5):
            now[0] = 4 * (seq - 2)
            move(seq, point)
            r.drain(scope)
            row = viewer.volatile.pop("pointers")["rows"][0]
            assert (row["seq"], row["ttl"]) == (seq, 10_000)
        now[0] = 16
        move(6, point)
        now[0] = 26
        r.drain(scope)
        assert "pointers" not in viewer.volatile

    now = [0.0]
    asyncio.run(run())


@pytest.mark.asyncio
async def test_click_keeps_its_own_position_permission_and_deadline():
    now = 0.0
    relay = PresenceRegistryController(clock=lambda: now).pointers
    room = ("org", "lead", "/", "")
    viewer = PausedWriter()
    for name, socket in [("lead", PausedWriter()), ("viewer", viewer)]:
        relay.subscribe(name, socket, name, name, room, 1)
    sender = relay.tabs["lead"]
    point = Position(pane="one", anchor="item", x=0.25, y=1)

    def press(seq, *, readers=None):
        assert relay.begin("lead", sender.epoch, 1, seq) is sender
        relay.publish(Sample(sender, seq, now, point, readers, click=True))

    relay.begin("lead", sender.epoch, 1, 1)
    relay.publish(Sample(sender, 1, now, point, None))
    relay.drain(room)
    assert viewer.volatile.pop("pointers")["rows"][0]["seq"] == 1
    press(2)
    relay.begin("lead", sender.epoch, 1, 3)
    relay.publish(Sample(sender, 3, now, point.model_copy(update={"x": 0.75}), None))
    relay.drain(room)
    cue, movement = viewer.volatile.pop("pointers")["rows"]
    assert (cue["seq"], cue["ttl"], cue["click"], cue["point"]["x"]) == (2, 700, True, 0.25)
    assert (movement["seq"], movement["point"]["x"]) == (3, 0.75)
    assert "click" not in movement
    press(4, readers=set())
    relay.drain(room)
    assert not viewer.volatile
    press(5)
    now = 0.7
    relay.drain(room)
    assert not viewer.volatile


def test_private_wire_ignores_independent_tab_and_revoked_historical_grant():
    w = World()
    leader_token = w.sign_up()
    w.signed(leader_token)
    assert w.client.post("/api/v1/organizations", json={"code": "acme", "name": "Acme"}).is_success
    email = "viewer@example.org"
    invite = w.client.post("/api/v1/organizations/invitations", json={"code": "acme", "email": email, "is_admin": True})
    viewer_token = w.sign_up(email=email, name="Viewer")
    w.signed(viewer_token)
    assert w.client.post(
        "/api/v1/invitations/accept", json={"invitation_id": invite.json()["invitation"]["id"]}
    ).is_success
    page = "/core/settings/users"
    query = "mode=side_by_side&from=2026-12-01T00%3A00%3A00Z&at=2026-12-02T00%3A00%3A00Z"
    w.plugins.administration_snapshot = AsyncMock(
        side_effect=lambda org, section, at: [{"id": "known"}] if at.day == 1 else []
    )
    with w.client, ExitStack() as opened:

        def connect(token, binding=None):
            w.signed(token)
            binding = binding or join(w)
            ws = opened.enter_context(w.client.websocket_connect(SOCKET, headers=ORIGIN))
            attach(ws, binding)
            return ws, binding

        def read(ws, **kwargs):
            return report(ws, page, query, pointers=True, **kwargs)

        def send(ws, epoch, seq, pane="a"):
            ws.send_json(
                {
                    "type": "pointer",
                    "view": 1,
                    "epoch": epoch,
                    "seq": seq,
                    "point": {"pane": pane, "anchor": "users:known", "x": seq / 10, "y": 0.5},
                }
            )

        def buffered(ws):
            # An ordered command response serves as the fence after the relay tick.
            sleep(0.08)
            ws.send_json(
                {"type": "view", "view": 1, "page": page, "query": query, "pointers": True, "collaboration": True}
            )
            rows = []
            while (event := ws.receive_json())["type"] != "follow_state":
                rows.extend(event.get("rows", []))
            return rows

        lead, _ = connect(leader_token)
        target = read(lead)["self"]
        follower, binding = connect(viewer_token)
        person = read(follower)["self"]
        follower.send_json({"type": "follow", "target": target, "revision": 0, "request_id": "start"})
        assert result(follower)["status"] == "ok"
        outsider, _ = connect(viewer_token)
        assert read(outsider, active=True)["pointer_epoch"] is None
        tree = {"branches": ["a" * 24], "collapsed": False}
        focus = {"selection": "users:known", "legend": True}
        shell = {"tree": tree, "panels": {"one": focus, "a": focus, "b": focus}}
        lead_epoch = read(lead, shell=shell)["pointer_epoch"]
        observed = read(follower)
        assert observed["shell"]["tree"] == tree
        assert observed["shell"]["panels"] == {"a": focus, "b": {"legend": True}}
        assert read(outsider)["shell"] == {}
        tooltip = {"anchor": "users:known", "kind": "tooltip"}
        read(lead, cards={"a": tooltip}, shell={"panels": {"a": focus, "b": {"selection": "users:known"}}})
        shared = read(follower)
        assert shared["cards"] == {"a": tooltip}
        assert shared["shell"] == {"history": False, "panels": {"a": focus}}
        read(lead, cards={}, shell=shell)
        epoch = observed["pointer_epoch"]
        send(outsider, epoch, 1)
        assert buffered(lead) == []
        send(lead, lead_epoch, 2)
        assert buffered(follower)[0]["point"]["pane"] == "a"
        assert buffered(outsider) == []
        read(follower, active=True)
        send(follower, epoch, 3)
        assert buffered(lead)[0]["id"] == person
        send(follower, epoch, 4, "b")
        assert all(row["point"] is None for row in buffered(lead))
        w.signed(leader_token)
        assert w.client.post(
            "/api/v1/organizations/users/administrator", json={"code": "acme", "user_id": person, "is_admin": False}
        ).is_success
        restored, _ = connect(viewer_token, binding)
        inaccessible = read(restored)
        assert inaccessible["pointer_epoch"] is None
        assert inaccessible["shell"] == {}
        send(restored, epoch, 5)
        assert not any(row.get("point") for row in buffered(lead))


@pytest.mark.parametrize(
    "change", [{"x": float("nan")}, {"y": 1.01}, {"anchor": "x" * 201}, {"pane": "left"}, {"private": "text"}]
)
def test_invalid_pointer_position(change):
    with pytest.raises(ValidationError):
        Position.model_validate({"pane": "a", "anchor": "row", "x": 0, "y": 0, **change})
    for invalid in ("0.5", True):
        with pytest.raises(ValidationError):
            Position.model_validate({"pane": "a", "anchor": "row", "x": invalid, "y": 0})


def test_canvas_background_position_uses_bounded_scene_coordinates():
    point = {"pane": "one", "anchor": "canvas:background", "x": -280.25, "y": 750.5}
    assert Position.model_validate(point).model_dump() == point
    for invalid in (float("inf"), 100_000_001):
        with pytest.raises(ValidationError):
            Position.model_validate({**point, "x": invalid})


def test_panel_point_does_not_relax_record_bounds():
    point = {"pane": "a", "anchor": "panel:viewport", "x": 441.5, "y": 90}
    assert Position.model_validate(point).model_dump() == point
    for invalid in ({"x": -1}, {"y": 100_001}, {"anchor": "users:alex"}):
        with pytest.raises(ValidationError):
            Position.model_validate({**point, **invalid})


@pytest.mark.parametrize(
    "invalid",
    [
        {"tree": {"branches": ["org/secret"], "collapsed": False}},
        {"tree": {"branches": ["a" * 24] * 129, "collapsed": True}},
        {"panels": {"one": {"legend": "yes"}}},
        {"panels": {"a": {"selection": "x" * 201}}},
        {"panels": {"b": {"label": "private"}}},
    ],
)
def test_branch_and_selection_wire_rejects_labels_and_unbounded_values(invalid):
    from maxitor.core.presence.actions.read_presence_action import ShellView

    with pytest.raises(ValidationError):
        ShellView.model_validate(invalid)


def test_dialog_job_title_retains_the_existing_panel_wire_name():
    from maxitor.core.presence.shared_anchors import CardAnchor

    for anchor in ("users:known", "dialog:invite"):
        card = {"kind": "dialog", "anchor": anchor, "fields": {"jobTitle": "Designer"}}
        assert CardAnchor.model_validate(card).model_dump(by_alias=True, exclude_none=True) == card
        with pytest.raises(ValidationError):
            CardAnchor.model_validate({**card, "fields": {"job_title": "Designer"}})


def test_wire_rejects_oversize_before_dispatch():
    from starlette.websockets import WebSocketDisconnect

    w = World()
    w.signed(w.sign_up())
    assert w.client.post("/api/v1/organizations", json={"code": "acme", "name": "Acme"}).is_success
    with w.client, w.client.websocket_connect(SOCKET, headers=ORIGIN) as ws:
        attach(ws, join(w))
        ws.send_json({"type": "pointer", "point": {"anchor": "x" * 4096}})
        with pytest.raises(WebSocketDisconnect) as stopped:
            ws.receive_json()
        assert stopped.value.code == 4413


@pytest.mark.asyncio
async def test_pending_record_grant_is_checked_at_dispatch_and_again_after_split():
    import asyncio

    r = PresenceRegistryController().pointers
    scope = ("org", "root", "/notes/item", "")
    root, viewer = PausedWriter(), PausedWriter()
    for binding, socket in [("root", root), ("viewer", viewer)]:
        r.subscribe(binding, socket, binding, binding, scope, 1)
    allowed = True

    async def check(sample, members):
        assert sample.check_code == "acme"
        return set(members) if allowed else set()

    r.authorize = check

    def move(sequence):
        sender = r.tabs["root"]
        assert r.begin("root", sender.epoch, 1, sequence) is sender
        r.publish(
            Sample(
                sender,
                sequence,
                r.clock(),
                Position(pane="one", anchor="note:private", x=sequence / 10, y=0),
                None,
                "acme",
            )
        )

    move(1)
    allowed = False
    r.drain(scope)
    await r.rooms[scope].checking
    rows = viewer.volatile["pointers"]["rows"]
    assert rows == [{"id": "root", "seq": 1, "point": None}]
    checked = asyncio.Event()
    release = asyncio.Event()

    async def slow(sample, members):
        checked.set()
        await release.wait()
        return set(members)

    r.authorize = slow
    move(2)
    r.drain(scope)
    task = r.rooms[scope].checking
    await checked.wait()
    r.leave("viewer")
    release.set()
    await asyncio.gather(task, return_exceptions=True)
    assert viewer.volatile["pointers"]["type"] == "pointer_reset"


def test_seven_signed_in_people_receive_only_their_component_on_the_socket():
    w = World()
    admin = w.sign_up()
    w.signed(admin)
    assert w.client.post("/api/v1/organizations", json={"code": "acme", "name": "Acme"}).is_success
    tokens = {"A": admin}
    for name in "BCDEFG":
        email = name.lower() + "@example.org"
        w.signed(admin)
        invite = w.client.post(
            "/api/v1/organizations/invitations", json={"code": "acme", "email": email, "is_admin": True}
        )
        tokens[name] = w.sign_up(email=email, name=name)
        w.signed(tokens[name])
        assert w.client.post(
            "/api/v1/invitations/accept", json={"invitation_id": invite.json()["invitation"]["id"]}
        ).is_success
    page = "/core/settings/organization"
    view = {"type": "view", "view": 1, "page": page, "collaboration": True, "pointers": True}
    with w.client, ExitStack() as opened:
        sockets, ids = {}, {}
        for name, token in tokens.items():
            w.signed(token)
            ws = sockets[name] = opened.enter_context(w.client.websocket_connect(SOCKET, headers=ORIGIN))
            attach(ws, join(w))
            ids[name] = report(ws, page, pointers=True)["self"]
        revision = 0

        def follow(person, leader):
            nonlocal revision
            ws = sockets[person]
            ws.send_json(
                {
                    "type": "follow",
                    "request_id": str(revision),
                    "revision": revision,
                    "target": ids[leader] if leader else None,
                }
            )
            answer = result(ws)
            assert answer["status"] == "ok"
            revision = answer["revision"]

        def exercise(groups, seq):
            observed = {name: set() for name in sockets}

            def fence(name):
                ws = sockets[name]
                ws.send_json(view)
                while True:
                    frame = ws.receive_json()
                    if frame["type"] == "follow_state":
                        return frame["pointer_epoch"]
                    for row in frame.get("rows", []):
                        if row["point"] is not None and row["seq"] == seq:
                            observed[name].add(row["id"])

            grants = {name: fence(name) for name in sockets}
            for name, ws in sockets.items():
                if grants[name]:
                    ws.send_json(
                        {
                            "type": "pointer",
                            "epoch": grants[name],
                            "view": 1,
                            "seq": seq,
                            "point": {"pane": "one", "anchor": "organization:acme", "x": seq / 10, "y": 0.25},
                        }
                    )
            for name in sockets:
                fence(name)
            sleep(0.08)
            for name in sockets:
                fence(name)
                group = next((group for group in groups if name in group), "")
                assert observed[name] == {ids[peer] for peer in group if peer != name}
                assert bool(grants[name]) == bool(group)

        for person, leader in [("A", "B"), ("B", "C"), ("D", "C"), ("E", "F")]:
            follow(person, leader)
        exercise(["ABCD", "EF"], 1)
        follow("B", None)
        exercise(["AB", "CD", "EF"], 2)
