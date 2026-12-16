"""Check routing in the running host, including release and installation decisions."""

import json
from datetime import timedelta

import pytest
from events_host import BIRCH, service
from fixtures_events import BEGIN, copies, install, observer, offered, publish, subscribe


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
    from uuid import uuid4

    from fixtures_events import Extended, Message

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
            await db.execute(
                "UPDATE plugin_event_types SET payload_schema=$2 WHERE id=$1",
                event,
                json.dumps(Extended.model_json_schema()),
            )
            extra = offered("GrownEvent")
            mixed = offered("GrownEvent", channel="security", level="info")
            result = await client.submit([extra, mixed])
            assert result.json()["results"][1]["reason"] == "invalid_payload"
            assert not await copies(db, mixed)
            for row in (original, extra):
                (copy,) = [x for x in await copies(db, row) if x["subscriber_key"] == "io.test.growth"]
                assert copy["envelope_kind"] == "any"
                assert json.loads(copy["body"])["fields"] == row["fields"]
    finally:
        await db.close()
