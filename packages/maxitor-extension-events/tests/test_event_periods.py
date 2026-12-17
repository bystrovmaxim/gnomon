"""Check the boundary of an installation across upgrades, gaps and batches."""

import asyncio
from contextlib import asynccontextmanager
from datetime import timedelta
from uuid import uuid4

import pytest
from events_host import BIRCH, ORG, WRITER, service
from fixtures_events import BEGIN, copies, install, observer, offered, publish, subscribe
from maxitor.core.plugins.storage.plugins_storage import PluginsStorage
from maxitor.core.storage.organization_lifecycle_guard import lifecycle_lock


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
