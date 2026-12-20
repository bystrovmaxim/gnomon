"""Check the boundary of an installation across upgrades, gaps and batches."""

import asyncio
from contextlib import asynccontextmanager
from datetime import timedelta
from hashlib import sha256
from uuid import uuid4

import pytest
from events_host import BIRCH, ORG, WRITER, service
from fixtures_events import (
    BEGIN,
    TEN,
    copies,
    dependency,
    install,
    observer,
    offered,
    period,
    publish,
    replace_release,
    subscribe,
)
from maxitor.core.plugins.storage.plugins_storage import PluginsStorage
from maxitor.core.storage.organization_lifecycle_guard import lifecycle_lock


async def test_optional_return_never_backfills_the_gap_or_replays_empty_decisions(database):
    db = await observer(database)
    try:
        event = "ReturnedEvent"
        await publish(db, event)
        subscriber, version = await install(db, "io.test.continues", optional=True)
        await subscribe(db, version, event)
        first = await period(db, subscriber, event)
        before, start, gap, resumed = rows = [
            offered(event, written_at=at.isoformat())
            for at in (TEN - timedelta(microseconds=1), TEN, TEN.replace(minute=15), TEN.replace(minute=20))
        ]
        async with service(database) as client:
            assert (await client.submit([before, start])).status_code == 200
            assert not await copies(db, before)
            (original,) = await copies(db, start)
            assert original["optional_period_id"] == first
        await db.execute(
            "UPDATE plugin_event_periods SET ended_at=$2, updated_at=$2 WHERE id=$1", first, TEN.replace(minute=10)
        )
        second = await period(db, subscriber, event, TEN.replace(minute=20))
        assert first != second
        async with service(database) as client:
            assert (await client.submit([gap, resumed])).status_code == 200
            response = await client.submit(rows)
            assert response.json()["results"] == [{"id": row["id"], "status": "accepted"} for row in rows]
        assert not await copies(db, before) and not await copies(db, gap)
        assert await copies(db, start) == [original]
        (fresh,) = await copies(db, resumed)
        assert fresh["optional_period_id"] == second
        assert fresh["enabled_since"] == original["enabled_since"] == BEGIN
        assert fresh["event_queue_id"] == original["event_queue_id"]
        assert (original["position"], fresh["position"]) == (1, 2)
    finally:
        await db.close()


@pytest.mark.parametrize(
    ("database", "into_optional"), [("into_required", False), ("into_optional", True)], indirect=["database"]
)
async def test_switching_dependency_kind_only_resets_that_source(database, into_optional):
    db = await observer(database)
    try:
        switch = TEN.replace(minute=10)
        event = "ChangedBasis"
        await publish(db, event)
        other, key = "io.test.prices", str(uuid4())
        _, source = await install(db, other, direct=False)
        await db.execute("UPDATE plugin_version SET service_key_hash=$2 WHERE id=$1", source, sha256(key.encode()).hexdigest())
        await db.execute("INSERT INTO plugin_event_captures VALUES ($1)", source)
        await publish(db, "PriceChanged", source=source)
        item, original = await install(db, "io.test.mixed", optional=not into_optional)
        switched = await replace_release(db, item, switch, "1.1.0", optional=into_optional)
        current = await replace_release(db, item, TEN.replace(minute=15), "1.2.0", optional=into_optional)
        for version in (original, switched, current):
            await dependency(db, version, other)
            await subscribe(db, version, event)
            await subscribe(db, version, "PriceChanged", ordinal=1, writer=other)
        if into_optional:
            expected = await period(db, item, event, switch)
        else:
            await period(db, item, event, end=switch)
            expected = None
        delayed = offered(event, written_at=(switch - timedelta(microseconds=1)).isoformat())
        boundary = offered(event, written_at=switch.isoformat())
        async with service(database) as client:
            assert (await client.submit([delayed, boundary])).status_code == 200
        assert not await copies(db, delayed)
        (new,) = await copies(db, boundary)
        assert new["optional_period_id"] == expected
        unchanged = offered("PriceChanged", written_at=BEGIN.isoformat())
        async with service(database, service_key=key) as client:
            assert (await client.submit([unchanged])).status_code == 200
        (prior,) = await copies(db, unchanged)
        assert prior["optional_period_id"] is None
        assert prior["enabled_since"] == new["enabled_since"] == BEGIN
        assert prior["event_queue_id"] == new["event_queue_id"]
        assert (new["position"], prior["position"]) == (1, 2)
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_enablement_starts_survive_a_version_switch_but_never_a_gap(database):
    db = await observer(database)
    try:
        await publish(db, "OpenedEvent")
        item, release = await install(db, "io.test.continuous")
        await subscribe(db, release, "OpenedEvent")
        switch = BEGIN + timedelta(days=3)
        newer = uuid4()
        await db.execute(
            "INSERT INTO plugin_version SELECT $1,plugin_id,NULL FROM plugin_version WHERE id=$2", newer, release
        )
        await db.execute("INSERT INTO plugin_dependency VALUES($1,$2)", newer, WRITER)
        await subscribe(db, newer, "OpenedEvent")
        await db.execute("UPDATE organization_plugin_versions SET valid_to_at=$2 WHERE id=$1", item, switch)
        await db.execute("UPDATE organization_plugin SET plugin_version_id=$2 WHERE id=$1", item, newer)
        await db.execute(
            "INSERT INTO organization_plugin_versions VALUES($1,$2,$3,'enabled',$4,NULL)", item, ORG, newer, switch
        )
        async with service(database) as client:
            early = offered("OpenedEvent", written_at=BEGIN.isoformat())
            assert (await client.submit([early])).status_code == 200
            (old,) = await copies(db, early)
            assert old["enabled_since"] == BEGIN and old["position"] == 1
            await db.execute(
                "UPDATE organization_plugin_versions SET valid_to_at=$2 WHERE id=$1 AND plugin_version_id=$3",
                item,
                switch - timedelta(seconds=1),
                release,
            )
            late = offered("OpenedEvent", written_at=(switch - timedelta(microseconds=1)).isoformat())
            boundary = offered("OpenedEvent", written_at=switch.isoformat())
            assert (await client.submit([early, late, boundary])).status_code == 200
            assert not await copies(db, late)
            (new,) = await copies(db, boundary)
            assert new["enabled_since"] == switch and new["position"] == 2
            assert new["event_queue_id"] == old["event_queue_id"]
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_each_record_gets_fresh_candidates_in_the_same_batch(database, monkeypatch):
    db = await observer(database)
    try:
        await publish(db, "EditedEvent")
        _, steady = await install(db, "io.test.always")
        await subscribe(db, steady, "EditedEvent")
        previous, ending = await install(db, "io.test.ends")
        await subscribe(db, ending, "EditedEvent")
        original = PluginsStorage.event_period
        seen = []

        @asynccontextmanager
        async def between(store, org, *, activating=False):
            async with original(store, org, activating=activating):
                yield
            seen.append(org)
            if len(seen) == 1:
                await db.execute("UPDATE organization_plugin SET state='disabled' WHERE id=$1", previous)
                _, arriving = await install(db, "io.test.new", start=BEGIN + timedelta(seconds=1))
                await subscribe(db, arriving, "EditedEvent")

        monkeypatch.setattr(PluginsStorage, "event_period", between)
        async with service(database) as client:
            rows = [offered("EditedEvent", written_at=(BEGIN + timedelta(seconds=n)).isoformat()) for n in (0, 0, 1)]
            assert (await client.submit(rows)).status_code == 200
            assert seen == [ORG, ORG, ORG]
            assert [[entry["subscriber_key"] for entry in await copies(db, row)] for row in rows] == [
                ["io.test.always", "io.test.ends"],
                ["io.test.always"],
                ["io.test.always", "io.test.new"],
            ]
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_shared_intake_allows_other_readers_and_blocks_only_matching_transitions(database):
    first, second = await observer(database), await observer(database)
    try:
        async with first.transaction():
            await lifecycle_lock(first, ORG, exclusive=False)
            async with second.transaction():
                await asyncio.wait_for(lifecycle_lock(second, ORG, exclusive=False), 1)
                await asyncio.wait_for(lifecycle_lock(second, BIRCH, exclusive=True), 1)
            async with second.transaction():
                with pytest.raises(TimeoutError):
                    await asyncio.wait_for(lifecycle_lock(second, ORG, exclusive=True), 0.1)
        async with second.transaction():
            await asyncio.wait_for(lifecycle_lock(second, ORG, exclusive=True), 1)
    finally:
        await first.close()
        await second.close()
