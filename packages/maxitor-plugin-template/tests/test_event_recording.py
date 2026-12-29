"""Notes uses the standard SDK and HTTP API with no local queue."""

import asyncio
import json

import httpx
import pytest
from maxitor_notes.actions.add_item_action import AddItemAction, AddItemParams
from maxitor_notes.actions.rename_item_action import RenameItemAction, RenameItemParams
from maxitor_notes.events import ItemAddedEvent, ItemRenamedEvent
from maxitor_notes.storage.notes_storage import NOTES_CONNECTION_KEY
from maxitor_plugin_sdk.events.intake_client import IntakeClient
from maxitor_plugin_sdk.events.machine import EventMachine
from maxitor_plugin_sdk.events.writer_settings import WriterSettings
from maxitor_plugin_sdk.roles import MemberRole

from aoa.action_machine.intents.entities import entities
from tests.test_notes_actions import ACME, ITEM, MOMENT, ScriptedNotesStorage, _context


@entities(*ScriptedNotesStorage._entities_info)
class ReversalStorage(ScriptedNotesStorage):
    """A separate user action restores the earlier title."""

    async def rename_item(self, organization_id, item_id, title, base_moment, editor_id, operation):
        assert title == "Payments"
        return "Billing", MOMENT, True


@pytest.mark.asyncio
async def test_notes_posts_to_core_without_own_storage(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    posted = []

    async def blocked(request):
        if request.url.path.endswith("service-token"):
            return httpx.Response(200, json={"token": "service"})
        if request.url.path.endswith("accept"):
            posted.extend(json.loads(request.content)["records"])
            return httpx.Response(200, json={"results": [{"id": row["id"], "status": "accepted"} for row in json.loads(request.content)["records"]]})
        return httpx.Response(200, json={})

    catalog = {}
    for event in (ItemAddedEvent, ItemRenamedEvent):
        name = "acme.notes:" + event.__name__
        catalog[name] = {"qualified_name": name, "organization": "address",
                         "payload": event.model_json_schema(mode="serialization"), "pairs": []}
    contract = {"producer": "acme.notes", "capture": True, "catalog": catalog}
    settings = WriterSettings("fixture", "https://core.invalid", "key")
    intake = IntakeClient(settings.base_url, "key", transport=httpx.MockTransport(blocked))
    ctx = _context("acme", (MemberRole,))
    async with asyncio.timeout(5), EventMachine(contract, settings, intake=intake) as writer:
        run = writer.machine.run
        storage = {NOTES_CONNECTION_KEY: ScriptedNotesStorage()}
        await run(ctx, AddItemAction(), AddItemParams(title="Payments"), storage)
        assert len(posted) == 1
        params = RenameItemParams(item_id=ITEM, title="Billing", base_moment=MOMENT)
        await run(ctx, RenameItemAction(), params, storage)
        await run(ctx, RenameItemAction(), params, {NOTES_CONNECTION_KEY: ScriptedNotesStorage(renamed=False)})
        undo = RenameItemParams(item_id=ITEM, title="Payments", base_moment=MOMENT)
        await run(ctx, RenameItemAction(), undo, {NOTES_CONNECTION_KEY: ReversalStorage()})
    assert not list(tmp_path.iterdir())
    assert [row["event"] for row in posted] == ["ItemAddedEvent", "ItemRenamedEvent", "ItemRenamedEvent"]
    assert all(row["organization_id"] == ACME and row["fields"]["item_id"] == ITEM for row in posted)
    assert posted[0]["fields"] == {"item_id": ITEM, "title": "Payments"}
    assert posted[1]["fields"]["new_title"] == "Billing"
    assert len({row["id"] for row in posted}) == 3


@pytest.mark.asyncio
async def test_commit_before_log_has_no_record_to_recover(tmp_path):
    """Stop at the storage return boundary before the action reaches box.info."""
    persisted = []

    @entities(*ScriptedNotesStorage._entities_info)
    class InterruptedStorage(ScriptedNotesStorage):
        async def commit(self):
            await super().commit()
            persisted.append(ITEM)
            raise asyncio.CancelledError

    async def blocked(request):
        assert not request.url.path.endswith("/accept")
        return httpx.Response(200, json={"token": "key"})

    settings = WriterSettings("fixture", "https://core.invalid", "key")
    intake = IntakeClient(settings.base_url, "key", transport=httpx.MockTransport(blocked))
    contract = {"producer": "acme.notes", "capture": True, "catalog": {
        "acme.notes:ItemAddedEvent": {
            "qualified_name": "acme.notes:ItemAddedEvent", "organization": "address",
            "payload": ItemAddedEvent.model_json_schema(mode="serialization"), "pairs": [],
        },
    }}
    async with EventMachine(contract, settings, intake=intake) as writer:
        with pytest.raises(asyncio.CancelledError):
            await writer.machine.run(
                _context("acme", (MemberRole,)), AddItemAction(), AddItemParams(title="Payments"),
                {NOTES_CONNECTION_KEY: InterruptedStorage()},
            )
        assert writer.sender.pending == 0
    assert persisted == [ITEM]
