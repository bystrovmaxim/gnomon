"""Check routing in the running host, including release and installation decisions."""

import json
from datetime import timedelta
from hashlib import sha256
from uuid import uuid4

import pytest
from events_host import BIRCH, ORG, VERSION, WRITER, service
from fixtures_events import (
    BEGIN,
    TEN,
    Extended,
    Message,
    copies,
    grant,
    install,
    observer,
    offered,
    period,
    publish,
    replace_release,
    subscribe,
)
from maxitor.core.extension_api.events import (
    EnabledResult,
    EventCoverage,
    Installation,
    IntakeParams,
    Routing,
    VersionResult,
)
from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID
from maxitor_plugin_sdk.events.machine import EventMachine
from maxitor_plugin_sdk.events.received_event import ReceivedEvent
from pydantic import BaseModel, ConfigDict

from aoa.action_machine.context import Context, UserInfo


class Stock(BaseModel):
    model_config = ConfigDict(extra="forbid")
    quantity: int


async def test_only_the_authorized_ordinal_and_exact_offer_may_choose_a_projection(packaged):
    from maxitor_events.actions.route_event_action import RouteEventAction

    row = offered("StockChanged", written_at=TEN.isoformat())
    named = EventCoverage(
        id=uuid4(), started_at=TEN, event_name=row["event"], channel="business", level="info",
        full_input=False, ordinals=(2,),
    )
    full = named.model_copy(update={"id": uuid4(), "full_input": True, "ordinals": (5,)})
    subscriber = Installation(
        key="io.test.stock", installation=uuid4(), release=str(uuid4()), since=BEGIN,
        coverage=(
            named,
            full.model_copy(update={"event_name": "WrongEvent"}),
            full.model_copy(update={"channel": "security"}),
            full.model_copy(update={"level": "warning"}),
            full.model_copy(update={"ordinals": (4,)}),
        ),
    )
    writer = Installation(key=WRITER, installation=uuid4(), release=VERSION, since=BEGIN)
    enabled = EnabledResult(organization=ORG, address="atlas", source=writer, candidates=(subscriber,), journal=None)
    source = VersionResult(
        owner=WRITER, release=VERSION, rules=(), payload=json.dumps(Extended.model_json_schema()), offered=True, capture=True
    )
    rule = {
        "from": WRITER, "events": [row["event"]], "channels": "any", "levels": "any", "receiver": "/events/input",
        "schema": ReceivedEvent[Message].model_json_schema(),
    }
    release = VersionResult(
        owner=subscriber.key, release=subscriber.release, capture=False, payload=None, offered=False,
        rules=(json.dumps(rule), json.dumps({**rule, "events": "any"})), ordinals=(2, 5),
    )
    params = IntakeParams(
        id=row["id"], writer=WRITER, release=VERSION, record=json.dumps(row), reason=None,
        routing=Routing(enabled=enabled, source=source, releases=(release,)),
    )
    result = await EventMachine().machine.run(
        Context(user=UserInfo(user_id="events", roles=())), RouteEventAction(), params, {}
    )
    (copy,) = result.destinations
    assert copy.kind == "named" and copy.optional_period_id == named.id
    assert json.loads(copy.content)["fields"] == {"title": "Coffee"}


@pytest.mark.parametrize("database", ["contracts"], indirect=True)
async def test_grouped_rules_wait_for_every_offer_but_independent_ones_keep_the_authorized_start(database):
    db = await observer(database)
    try:
        created, cancelled = "OrderCreated", "OrderCancelled"
        await publish(db, created)
        await publish(db, "StockCounted", schema=Stock)
        separate, individual = await install(db, "io.test.separate", optional=True)
        grouped, together = await install(db, "io.test.grouped", optional=True)
        await subscribe(db, individual, cancelled)
        await subscribe(db, individual, created, ordinal=1)
        await subscribe(db, together, [created, cancelled])
        await subscribe(db, together, "StockCounted", ordinal=1)
        start = await period(db, separate, created)
        # Deliberately stale periods must not override a missing offer or an incompatible payload.
        stale = await period(db, grouped, created)
        await period(db, grouped, "StockCounted")
        original = offered(created, written_at=TEN.isoformat())
        incompatible = offered("StockCounted", fields={"quantity": 3})
        async with service(database) as client:
            response = await client.submit([original, incompatible])
            assert [r["status"] for r in response.json()["results"]] == ["accepted", "accepted"]
            (saved,) = await copies(db, original)
            assert saved["optional_period_id"] == start
            assert not await copies(db, incompatible)

        upgrade = TEN.replace(minute=20)
        writer = await db.fetchval(
            "SELECT id FROM organization_plugin WHERE organization_id=$1 AND plugin_version_id=$2", ORG, VERSION
        )
        newer = await replace_release(db, writer, upgrade, "1.1.0")
        key = str(uuid4())
        await db.execute("UPDATE plugin_version SET service_key_hash=$2 WHERE id=$1", newer, sha256(key.encode()).hexdigest())
        await db.execute("INSERT INTO plugin_event_captures VALUES ($1)", newer)
        await publish(db, created, source=newer)
        await publish(db, cancelled, source=newer)
        await publish(db, "StockCounted", source=newer, schema=Stock)
        await db.execute("UPDATE plugin_event_periods SET ended_at=$2,updated_at=$2 WHERE id=$1", stale, upgrade)
        added = await period(db, separate, cancelled, upgrade)
        pair = [await period(db, grouped, event, upgrade) for event in (created, cancelled)]
        early = offered(created, written_at=TEN.replace(minute=15).isoformat())
        fresh = [offered(event, written_at=upgrade.isoformat()) for event in (created, cancelled)]
        async with service(database, service_key=key) as client:
            assert (await client.submit([early, *fresh])).status_code == 200
        assert await copies(db, original) == [saved]
        (prior,) = await copies(db, early)
        assert prior["optional_period_id"] == start and prior["position"] == 2
        for index, row in enumerate(fresh):
            both, single = await copies(db, row)
            assert both["optional_period_id"] == pair[index] and both["position"] == index + 1
            assert single["optional_period_id"] == (start, added)[index] and single["position"] == index + 3
    finally:
        await db.close()


@pytest.mark.parametrize("database", ["projection"], indirect=True)
async def test_reordered_rules_keep_named_history_and_start_full_and_future_matches_independently(database):
    db = await observer(database)
    try:
        event, newer = "BookOpened", "BookClosed"
        await publish(db, event)
        item, release = await install(db, "io.test.books", optional=True)
        await subscribe(db, release, event, channel="any", level="any")
        named = await period(db, item, event)
        journal = await grant(db)
        async with service(database) as client:
            original = offered(event, written_at=TEN.isoformat())
            assert (await client.submit([original])).status_code == 200
            (saved,) = [d for d in await copies(db, original) if d["subscriber_key"] != JOURNAL_ID]
            assert saved["optional_period_id"] == named
            selected = await replace_release(db, item, TEN.replace(minute=10), "1.1.0", optional=True)
            await subscribe(db, selected, event, channel="any", level="any")
            await subscribe(db, selected, "any", ordinal=1)
            full = await period(db, item, event, TEN.replace(minute=10), full=True)
            reordered = await replace_release(db, item, TEN.replace(minute=15), "1.2.0", optional=True)
            await subscribe(db, reordered, "any")
            await subscribe(db, reordered, event, ordinal=1, channel="any", level="any")
            await publish(db, newer)
            future = await period(db, item, newer, TEN.replace(minute=20), full=True)
            rows = [
                offered(event, written_at=(TEN.replace(minute=10) - timedelta(microseconds=1)).isoformat()),
                offered(event, written_at=TEN.replace(minute=10).isoformat()),
                offered(newer, written_at=TEN.replace(minute=15).isoformat()),
                offered(newer, written_at=TEN.replace(minute=20).isoformat()),
            ]
            assert (await client.submit(rows)).status_code == 200
        assert saved in await copies(db, original)
        ordinary = []
        for row in rows:
            deliveries = await copies(db, row)
            (log,) = [d for d in deliveries if d["subscriber_key"] == JOURNAL_ID]
            assert log["grant_generation"] == journal and log["optional_period_id"] is None
            ordinary.extend(d for d in deliveries if d["subscriber_key"] != JOURNAL_ID)
        assert [(d["position"], d["envelope_kind"], d["optional_period_id"]) for d in ordinary] == [
            (2, "named", named), (3, "any", full), (4, "any", future),
        ]
        assert [str(d["event_acceptance_id"]) for d in ordinary] == [rows[index]["id"] for index in (0, 1, 3)]
        assert [json.loads(d["body"])["fields"] for d in ordinary] == [
            {"title": "Coffee"}, rows[1]["fields"], rows[3]["fields"],
        ]
        assert all(d["enabled_since"] == BEGIN and str(d["optional_period_id"]) not in d["body"] for d in ordinary)
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_named_and_wildcard_projection_at_the_current_inclusive_period(database):
    db = await observer(database)
    try:
        await publish(db, "ChangedEvent")
        async with service(database) as client:
            empty = offered("ChangedEvent")
            assert (await client.submit([empty])).status_code == 200
            assert not await copies(db, empty)
            for key, reverse in (("io.test.any", False), ("io.test.reverse", True)):
                _, version = await install(db, key)
                for index, name in enumerate(("any", "ChangedEvent") if reverse else ("ChangedEvent", "any")):
                    await subscribe(db, version, name, ordinal=index)
            _, missing = await install(db, "io.test.indirect", direct=False)
            await subscribe(db, missing, "any")
            _, isolated = await install(db, "io.test.birch", org=BIRCH)
            await subscribe(db, isolated, "any")
            _, mute = await install(db, "io.test.otherchannel")
            await subscribe(db, mute, "any", channel="security")
            item, named = await install(db, "io.test.named")
            await subscribe(db, named, "ChangedEvent", channel="any", level="any")
            earlier = offered("ChangedEvent", written_at=(BEGIN - timedelta(microseconds=1)).isoformat())
            row = offered("ChangedEvent", written_at=BEGIN.isoformat())
            bad = offered("ChangedEvent", fields={"title": "x", "color": 4})
            result = await client.submit([earlier, row, bad])
            assert result.status_code == 200, result.text
            assert result.json()["results"][-1]["reason"] == "invalid_payload"
            assert not await copies(db, earlier) and not await copies(db, bad)
            deliveries = await copies(db, row)
            assert [x["subscriber_key"] for x in deliveries] == ["io.test.any", "io.test.named", "io.test.reverse"]
            assert [x["envelope_kind"] for x in deliveries] == ["any", "named", "any"]
            assert [json.loads(x["body"])["fields"] for x in deliveries] == [
                row["fields"],
                {"title": "Coffee"},
                row["fields"],
            ]
            assert all(x["position"] == 1 for x in deliveries)
            await db.execute("UPDATE organization_plugin SET state='disabled' WHERE id=$1", item)
            newer = offered("ChangedEvent")
            await client.submit([empty, row, newer])
            assert not await copies(db, empty)
            assert [x["position"] for x in await copies(db, newer)] == [2, 2]
            assert len(await copies(db, row)) == 3
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_failed_registry_read_cannot_commit_an_empty_decision(database):
    db = await observer(database)
    try:
        await publish(db, "RegistryEvent")
        row = offered("RegistryEvent")
        async with service(database) as client:
            await db.execute("ALTER TABLE plugin_event_subscriptions RENAME TO temporarily_unavailable")
            try:
                assert (await client.submit([row])).status_code == 503
                assert not await db.fetchval("SELECT 1 FROM event_submissions WHERE id=$1", row["id"])
            finally:
                await db.execute("ALTER TABLE temporarily_unavailable RENAME TO plugin_event_subscriptions")
            assert (await client.submit([row])).status_code == 200
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_event_wildcard_retains_optional_growth_without_crossing_offered_pairs(database):
    db = await observer(database)
    try:
        event = await publish(db, "GrownEvent", schema=Message)
        await db.execute("INSERT INTO plugin_event_offers VALUES ($1,$2,'security','warning')", uuid4(), event)
        _, version = await install(db, "io.test.growth")
        await subscribe(db, version, "GrownEvent", channel="business", level="any")
        await subscribe(db, version, "any", ordinal=1)
        async with service(database) as client:
            original = offered("GrownEvent", fields={"title": "Coffee"})
            assert (await client.submit([original])).status_code == 200
            payload = json.dumps(Extended.model_json_schema())
            await db.execute("UPDATE plugin_event_types SET payload_schema=$2, schema_digest=$3 WHERE id=$1",
                             event, payload, sha256(payload.encode()).hexdigest())
            extra = offered("GrownEvent")
            mixed = offered("GrownEvent", channel="security", level="info")
            result = await client.submit([extra, mixed])
            assert result.json()["results"][1]["status"] == "accepted"
            assert not await copies(db, mixed)
            for row in (original, extra):
                (copy,) = [x for x in await copies(db, row) if x["subscriber_key"] == "io.test.growth"]
                assert copy["envelope_kind"] == "any"
                assert json.loads(copy["body"])["fields"] == row["fields"]
    finally:
        await db.close()
