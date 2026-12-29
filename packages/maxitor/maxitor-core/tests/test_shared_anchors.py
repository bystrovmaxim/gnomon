"""The owner's snapshot and the current recipient both authorize every delivered card."""

from contextlib import ExitStack
from unittest.mock import AsyncMock

from tests.fakes import World
from tests.test_follow import report, result
from tests.test_presence import ORIGIN, SOCKET, attach, join


def test_historical_card_checks_side_record_group_and_current_role_on_the_wire() -> None:
    w = World()
    token = w.sign_up()
    w.signed(token)
    assert w.client.post("/api/v1/organizations", json={"code": "acme", "name": "Acme"}).is_success
    with w.client, ExitStack() as opened:

        def connect(login):
            w.signed(login)
            ws = opened.enter_context(w.client.websocket_connect(SOCKET, headers=ORIGIN))
            binding = join(w)
            attach(ws, binding)
            return ws, binding

        leader, _ = connect(token)
        target = report(leader)["self"]
        invite = w.client.post(
            "/api/v1/organizations/invitations",
            json={
                "code": "acme",
                "email": "viewer@example.org",
                "is_admin": True,
            },
        ).json()["invitation"]
        other = w.sign_up(email="viewer@example.org", name="Viewer")
        w.signed(other)
        assert w.client.post("/api/v1/invitations/accept", json={"invitation_id": invite["id"]}).is_success
        follower, binding = connect(other)
        person = report(follower)["self"]
        follower.send_json({"type": "follow", "target": target, "revision": 0, "request_id": "start"})
        assert result(follower)["status"] == "ok"
        outsider, _ = connect(other)
        page = "/core/settings/users"
        invite_dialog = {"anchor": "dialog:invite", "kind": "dialog", "fields": {"jobTitle": "Editor", "administrator": False}}
        report(leader, page, active=True, cards={"one": invite_dialog})
        assert report(follower, page)["cards"] == {"one": invite_dialog}
        assert report(outsider, page)["cards"] == {}
        query = "mode=side_by_side&from=2026-12-01T00%3A00%3A00Z&at=2026-12-02T00%3A00%3A00Z"
        w.plugins.administration_snapshot = AsyncMock(
            side_effect=lambda org, section, at: [{"id": "known"}] if at.day == 1 else []
        )
        card = {"anchor": "users:known", "kind": "card"}
        report(leader, page, query, active=True, cards={"a": card, "b": card})
        assert report(follower, page, query)["cards"] == {"a": card}
        assert report(outsider, page, query)["cards"] == {}
        report(leader, page, query, cards={"a": {**card, "anchor": "users:unlisted"}})
        assert report(follower, page, query)["cards"] == {}
        report(leader, page, query, cards={"a": card})
        assert report(follower, page, query)["cards"] == {"a": card}
        w.signed(token)
        assert w.client.post(
            "/api/v1/organizations/users/administrator",
            json={
                "code": "acme",
                "user_id": person,
                "is_admin": False,
            },
        ).is_success
        w.signed(other)
        restored = opened.enter_context(w.client.websocket_connect(SOCKET, headers=ORIGIN))
        attach(restored, binding)
        answer = report(restored, page, query)
        assert answer["blocked"] and answer["cards"] == {} and "users:known" not in str(answer)


async def test_diff_can_resolve_a_removed_record_from_its_earlier_snapshot() -> None:
    from maxitor.core.presence.shared_anchors import readable_cards

    world = World()
    world.plugins.administration_snapshot = AsyncMock(
        side_effect=lambda org, section, at: [{"id": "old"}] if at.day == 1 else []
    )
    member = {"is_admin": True, "id": "org"}
    cards = {"one": {"kind": "tooltip", "anchor": "users:old"}}
    query = "mode=diff&from=2026-12-01T00%3A00%3A00Z&at=2026-12-02T00%3A00%3A00Z"
    args = (world.plugins, None, member, "viewer", "session", "/core/settings/users")
    assert await readable_cards(*args, query, cards) == cards
    assert await readable_cards(*args, query.replace("mode=diff", "mode=one"), cards) == {}

async def test_dialog_identity_uses_the_viewers_page_and_role() -> None:
    from maxitor.core.presence.shared_anchors import readable_cards

    world = World()
    member = {"is_admin": True, "id": "org"}
    cards = {"one": {"kind": "dialog", "anchor": "dialog:invite"}}
    async def read(page, query=""):
        return await readable_cards(world.plugins, None, member, "viewer", "session", page, query, cards)
    assert await read("/core/settings/users") == cards
    assert await read("/core/settings/organization") == {}
    assert await read("/core/settings/users", "at=2026-12-01T00:00:00Z") == {}
    member["is_admin"] = False
    assert await read("/core/settings/users") == {}

def test_only_declared_fields_of_an_authorized_dialog_can_travel():
    import pytest
    from maxitor.core.presence.shared_anchors import CardAnchor
    from pydantic import ValidationError

    card = {"anchor": "dialog:invite", "kind": "dialog", "fields": {"jobTitle": "", "administrator": False}}
    assert CardAnchor.model_validate(card).model_dump(by_alias=True, exclude_none=True) == card
    private = "must not be relayed"
    for change in ({"fields": {"password": private}}, {"fields": {"otp": "123456"}},
                   {"anchor": "dialog:methods"}, {"kind": "tooltip"}):
        with pytest.raises(ValidationError):
            CardAnchor.model_validate({**card, **change})


async def test_plugin_dialog_follows_only_the_same_visible_installation() -> None:
    from maxitor.core.presence.shared_anchors import readable_cards

    world = World()
    row: dict[str, str | None] = {"row_id": "first", "row_state": "enabled"}
    world.plugins.plugin_for = AsyncMock(
        side_effect=lambda org, passport: row if (org, passport) == ("alpha", "io.test.notes") else None
    )
    member = {"is_admin": True, "id": "alpha"}
    page = "/core/settings/plugins"

    async def shown(dialog, query=""):
        cards = {"one": {"kind": "dialog", "anchor": "dialog:" + dialog}}
        return await readable_cards(world.plugins, None, member, "viewer", "session", page, query, cards) == cards

    assert await shown("details:io.test.notes:first")
    assert await shown("disable:io.test.notes:first")
    assert not await shown("details:io.test.notes")
    assert not await shown("details:io.test.notes:first:other")
    assert not await shown("remove:io.test.notes:first")
    assert not await shown("details:io.test.notes:first", "at=2026-12-01T00:00:00Z")
    row["row_state"] = "disabled"
    assert await shown("details:io.test.notes:first")
    assert await shown("enable:io.test.notes:first")
    row["row_state"] = "removing"
    assert not await shown("details:io.test.notes:first")
    row.update(row_id=None, row_state=None)
    assert await shown("details:io.test.notes:")
    assert await shown("install:io.test.notes")
    assert not await shown("details:io.test.notes:first")
    assert not await shown("install:io.test.notes:first")
    assert not await shown("details:io.test.private:")
    row.update(row_id="second", row_state="enabled")
    assert not await shown("details:io.test.notes:first")
    assert not await shown("disable:io.test.notes:first")
    assert await shown("details:io.test.notes:second")
    member["is_admin"] = False
    assert not await shown("details:io.test.notes:second")
