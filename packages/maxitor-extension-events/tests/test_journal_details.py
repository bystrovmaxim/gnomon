"""Only the two reviewed public Notes facts may supply a journal detail."""

import json
from hashlib import sha256
from uuid import UUID, uuid4

import pytest
from events_host import BIRCH, ORG, VERSION, WRITER, fact, service
from fixtures_events import copies, grant, observer, offered, publish, subscribe
from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID
from pydantic import BaseModel, ConfigDict


class Added(BaseModel):
    model_config = ConfigDict(extra="forbid")
    item_id: UUID
    title: str
    unreviewed: str


class Renamed(BaseModel):
    model_config = ConfigDict(extra="forbid")
    item_id: UUID
    old_title: str
    new_title: str


@pytest.mark.asyncio
async def test_public_details_and_no_metadata_downgrade_or_duplicate(database):
    db = await observer(database)
    notes = "io.github.bystrovmaxim.notes"
    try:
        await grant(db)
        journal = await db.fetchval("SELECT plugin_version_id FROM plugin_event_journals")
        await db.execute("INSERT INTO plugin_dependency VALUES($1,$2)", journal, notes)
        await subscribe(db, journal, "any", writer=notes)
        await db.execute("UPDATE plugin SET passport_id=$1 WHERE passport_id=$2", notes, WRITER)
        await db.execute("DELETE FROM plugin_event_types WHERE plugin_version_id=$1", VERSION)
        await publish(db, "ItemAddedEvent", schema=Added)
        await publish(db, "ItemRenamedEvent", schema=Renamed)
        item = str(uuid4())
        added = offered("ItemAddedEvent", fields={"item_id": item, "title": "First", "unreviewed": "private"})
        renamed = offered("ItemRenamedEvent", fields={"item_id": item, "old_title": "First", "new_title": "Final"})
        downgrade = fact()
        secret = {**fact(), "channel": "security"}
        async with service(database) as client:
            result = await client.submit([added, renamed, downgrade, secret])
            assert result.status_code == 200
            assert result.json()["results"][2]["reason"] == "invalid_payload"
            assert not await copies(db, downgrade)
            (first,), (last,), (private,) = [await copies(db, row) for row in (added, renamed, secret)]
            assert first["subscriber_key"] == JOURNAL_ID
            assert [first["position"], last["position"], private["position"]] == [1, 2, 3]
            assert json.loads(first["body"])["detail"] == {"item_id": item, "title": "First"}
            assert json.loads(last["body"])["detail"] == {"item_id": item, "old_title": "First", "title": "Final"}
            assert all(
                "fields" not in json.loads(x["body"]) and "private" not in x["body"] for x in (first, last, private)
            )
            assert "detail" not in json.loads(private["body"])
            long_title = offered("ItemAddedEvent", fields={"item_id": item, "title": "A" * 201, "unreviewed": "never"})
            assert (await client.submit([long_title])).status_code == 200
            (safe,) = await copies(db, long_title)
            assert "detail" not in json.loads(safe["body"])
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_core_fact_uses_its_organization_and_cannot_republish_transport_diagnostics(database):
    db = await observer(database)
    try:
        if not await db.fetchval("SELECT 1 FROM organization_journal_grants WHERE ended_at IS NULL"):
            await grant(db)
        key = str(uuid4())
        fields = {
            "organization_id": ORG,
            "invitation_id": str(uuid4()),
            "user_id": str(uuid4()),
            "account_id": str(uuid4()),
            "is_admin": False,
        }
        valid = offered("InvitationAcceptedEvent", fields=fields)
        foreign = offered("InvitationAcceptedEvent", fields=fields, organization_id=BIRCH)
        internal = {**fact(), "event": "EventDeliveryRetry"}
        async with service(database, credentials={"web": sha256(key.encode()).hexdigest()}, service_key=key) as client:
            result = await client.submit([valid, foreign, internal])
            assert [x.get("reason") for x in result.json()["results"]] == [None, "invalid_payload", "undeclared_event"]
            (entry,) = await copies(db, valid)
            assert entry["organization_id"] == UUID(ORG)
            assert not await copies(db, foreign) and not await copies(db, internal)
            assert not set(json.loads(entry["body"])).intersection({"fields", "detail", "account_id", "user_id"})
    finally:
        await db.close()
