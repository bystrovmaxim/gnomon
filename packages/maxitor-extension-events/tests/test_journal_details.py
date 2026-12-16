"""Journal grants receive declared plugin fields independently of subscription offers."""

import json
from hashlib import sha256
from uuid import UUID, uuid4

import pytest
from events_host import BIRCH, ORG, VERSION, WRITER, fact, service
from fixtures_events import copies, grant, observer, offered, publish, subscribe
from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID
from pydantic import BaseModel, ConfigDict


class Invoice(BaseModel):
    model_config = ConfigDict(extra="forbid")
    amount: int
    paid: bool
    lines: list[dict[str, str | None]]


@pytest.mark.asyncio
async def test_all_plugin_fields_with_and_without_an_offer(database):
    db = await observer(database)
    try:
        await grant(db)
        journal = await db.fetchval("SELECT plugin_version_id FROM plugin_event_journals")
        await db.execute("INSERT INTO plugin_dependency VALUES($1,$2)", journal, WRITER)
        await subscribe(db, journal, "any", writer=WRITER)
        await db.execute("DELETE FROM plugin_event_types WHERE plugin_version_id=$1", VERSION)
        await publish(db, "InvoiceEvent", schema=Invoice)
        data = {"amount": 0, "paid": False, "lines": [{"title": "Item", "color": None}]}
        public = offered("InvoiceEvent", fields=data)
        unoffered = offered("InvoiceEvent", fields=data, channel="security")
        legacy = dict(fact(), event="InvoiceEvent", channel="security")
        bad = [
            dict(fact(), event="InvoiceEvent"),
            offered("InvoiceEvent", fields={**data, "undeclared": True}, channel="security"),
            offered("InvoiceEvent", fields={**data, "lines": [{"token": "hidden"}]}, channel="security"),
            dict(fact(), event="InvoiceEvent", channel="security", fields=data),
        ]
        async with service(database) as client:
            result = await client.submit([public, unoffered, legacy, *bad])
            assert result.status_code == 200
            assert [row.get("reason") for row in result.json()["results"]] == [None] * 3 + ["invalid_payload"] * len(bad)
            for row in bad:
                assert not await copies(db, row)
            for row in (public, unoffered):
                (copy,) = await copies(db, row)
                assert copy["subscriber_key"] == JOURNAL_ID and copy["envelope_kind"] == "journal"
                assert json.loads(copy["body"])["fields"] == data
            (copy,) = await copies(db, legacy)
            assert "fields" not in json.loads(copy["body"])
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
