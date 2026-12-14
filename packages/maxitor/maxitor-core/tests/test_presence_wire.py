"""Check real socket deliveries against the participating tabs and their record grants."""

from contextlib import ExitStack
from time import sleep
from unittest.mock import AsyncMock

from tests.fakes import World
from tests.test_follow import report, result
from tests.test_presence import ORIGIN, SOCKET, attach, join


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
