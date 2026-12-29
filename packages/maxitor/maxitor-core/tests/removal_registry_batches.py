"""Check physical batches, query plans, isolation and progress against real tables."""

import asyncio
import json
from contextlib import AsyncExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

import asyncpg
import pytest
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from maxitor.core.plugins.storage.wheel_storage import WHEELS_CONNECTION_KEY, WheelStorage
from maxitor.plugin_installer.loop import INSTALLER
from maxitor_plugin_sdk.events.machine import EventMachine

from tests.removal_registry_fixtures import BATCH_NAMES, accept_batches, batch_releases, batch_rows


async def kept_rows(installer, beta):
    """Compare every field of Beta's rows and the isolated backup without logging values."""
    kept = []
    for relation in [f"{ns}.{name}" for ns in BATCH_NAMES for name in ("note", "note_tag", "note_versions")] + ["saved_copy"]:
        where = " WHERE organization_id=$1" if relation != "saved_copy" else ""
        row = await installer.fetchrow(
            f"SELECT count(*),sum(hashtextextended(to_jsonb(t)::text,0)) FROM {relation} t{where}", *((beta,) if where else ()),
        )
        kept.append(tuple(row))
    assert [row[0] for row in kept] == [80000] * 3 + [2501] * 4
    return kept


async def batch_plans(store, alpha, beta, tables):
    """Run the actual delete and progress SQL with EXPLAIN ANALYZE. Roll back even a successful trial."""
    _, child, history, parent = tables[:4]
    assert history.primary_key == ("organization_id", "id", "valid_from_at")
    db = store._require_connection()

    def nodes(plan):
        yield plan
        for nested in plan.get("Plans", ()):
            yield from nodes(nested)

    async def indexed(label, query, args, indexes=1):
        result = json.loads(await db.fetchval("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + query, *args))[0]
        plan = list(nodes(result["Plan"]))
        assert not any(n["Node Type"] == "Seq Scan" for n in plan), label
        paths = [n for n in plan if "Index Name" in n]
        assert len(paths) >= indexes and all("organization_id" in n.get("Index Cond", "") for n in paths), label
        print(label, [(n["Node Type"], n["Index Name"], n["Actual Rows"]) for n in paths],
              "shared blocks", sum(result["Plan"]["Shared " + key + " Blocks"] for key in ("Hit", "Read")))
        return result

    # Probe the same key and period in both tenants before inspecting any planner choices.
    with pytest.raises(RuntimeError, match="rollback collision"):
        async with store.transaction():
            affected = await db.fetchrow(store.removal_batch_sql(history), alpha, 1)
            assert await store.count_removal_rows(beta, (history,)) == 80000, "a reused key crossed organizations"
            assert await store.count_removal_rows(alpha, (history,)) == 2500, "valid_from_at must select one revision"
            assert affected["selected"] == affected["deleted"] == 1
            raise RuntimeError("rollback collision")

    with pytest.raises(RuntimeError, match="rollback plans"):
        async with store.transaction():
            probes = []
            with db.query_logger(probes.append):
                assert await store.has_removal_rows(alpha, history)
                assert await store.count_removal_rows(alpha, (history,)) == 2501
                await asyncio.sleep(0)
            assert len(probes) == 2
            for label, probe in zip(("presence", "progress"), probes, strict=True):
                await indexed(label, probe.query, probe.args)
            trial = await indexed("history selection and deletion", store.removal_batch_sql(history), (alpha, 1000), 2)
            limit = next(n for n in nodes(trial["Plan"]) if n["Node Type"] == "Limit")
            assert limit["Actual Rows"] == 1000
            assert await store.count_removal_rows(alpha, (history,)) == 1501
            assert await store.delete_removal_rows(alpha, child, 1000) == 1
            # PostgreSQL reports trigger calls but omits their nested plans. Explain the FK's child lookup separately.
            await indexed("foreign key", """SELECT 1 FROM ONLY notes_0_4_0.note_tag t
                           WHERE organization_id=$1 AND note_id=md5('1')::uuid FOR KEY SHARE OF t""", (alpha,))
            trial = await indexed("parent delete", store.removal_batch_sql(parent), (alpha, 1000), 2)
            assert any(t.get("Constraint Name") == "note_tag_k1" and t["Calls"] == 1 for t in trial["Triggers"])
            raise RuntimeError("rollback plans")


async def check_concurrent_writes(writer, alpha, beta, target):
    """Interleave independent transactions while the batch owner holds no change lock."""
    async with asyncio.timeout(3), writer.transaction():
        for org in (alpha, beta):
            assert await writer.fetchval("SELECT pg_try_advisory_xact_lock(hashtext($1))", f"organization:{org}")
        assert not await writer.fetch("SELECT * FROM plugin_write_selection($1)", alpha)
        assert await writer.fetchval("SELECT release_id FROM plugin_write_selection($1)", beta) == target.release
        assert await writer.execute(
            "UPDATE note SET body=body WHERE organization_id=$1 AND id=md5('1')::uuid", beta,
        ) == "UPDATE 1"


async def check_batches(core, installer, dsn, schemas, alpha, beta):
    """Own the commits, pause between them and read progress on separate read-only snapshots."""
    from maxitor.core.plugins.actions.read_removal_progress_action import (
        ReadRemovalProgressAction,
        ReadRemovalProgressParams,
    )
    from maxitor.core.plugins.actions.remove_plugin_batch_action import RemovePluginBatchAction, RemovePluginBatchParams
    from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import PluginRegistryStorageWrapper

    store = PluginRegistryStorage(connection_params=dsn, schemas=schemas)
    machine = EventMachine().machine
    async with AsyncExitStack() as stack:
        directory = stack.enter_context(TemporaryDirectory())
        wheels = WheelStorage(Path(directory) / "wheels")
        await store.open()
        stack.push_async_callback(store.close)
        connections = {REGISTRY: PluginRegistryStorageWrapper(store), WHEELS_CONNECTION_KEY: wheels}
        target, requester, password = await batch_releases(core, store, wheels, alpha, beta)
        writer = await asyncpg.connect(dsn, user="plg_notes_0_4_1", password=password)
        stack.push_async_callback(writer.close)
        assert await writer.fetchval("SELECT current_user") == "plg_notes_0_4_1"
        await batch_rows(installer, alpha, beta)
        kept = await kept_rows(installer, beta)
        tables = await accept_batches(core, store, machine, connections, target, requester)

        async def progress(expected):
            async with store.removal_snapshot():
                result = await machine.run(INSTALLER, ReadRemovalProgressAction(), ReadRemovalProgressParams(
                    organization=alpha, installation=target.installation,
                ), connections)
                assert result.available and result.remaining_records == expected, expected

        async def batch(limit):
            result = await machine.run(INSTALLER, RemovePluginBatchAction(), RemovePluginBatchParams(
                target=target, limit=limit,
            ), connections)
            assert store._require_connection().is_in_transaction()
            return result.deleted

        await batch_plans(store, alpha, beta, tables)
        remaining = 2 * (2501 + 1 + 1)
        await progress(remaining)
        with pytest.raises(RuntimeError, match="owner rollback"):
            async with store.transaction():
                assert await batch(1000) == 1
                assert not await store.has_removal_rows(alpha, tables[1])
                assert await installer.fetchval("SELECT count(*) FROM notes_0_4_0.note_tag WHERE organization_id=$1", alpha) == 1
                raise RuntimeError("owner rollback")
        await progress(remaining)
        for namespace, limit, sizes in ((BATCH_NAMES[0], 1000, (1000, 1000, 501)), (BATCH_NAMES[1], 600, (600, 600, 600, 600, 101))):
            history = 2501
            for table, count in (("note_tag", 1), *(("note_versions", n) for n in sizes), ("note", 1)):
                async with store.transaction():
                    assert await batch(limit) == count
                remaining -= count
                await progress(remaining)
                if table == "note_versions":
                    history -= count
                    first = await installer.fetchval(
                        f"""SELECT extract(epoch FROM min(valid_from_at)-timestamptz '2023-01-01 UTC')::int
                            FROM {namespace}.note_versions WHERE organization_id=$1""", alpha,
                    )
                    assert first == (2502 - history if history else None)
                else:
                    assert not await installer.fetchval(
                        f"SELECT EXISTS(SELECT 1 FROM {namespace}.{table} WHERE organization_id=$1)", alpha,
                    )
                assert not store._require_connection().is_in_transaction()
                await check_concurrent_writes(writer, alpha, beta, target)
            print(namespace, "history", sizes, "remaining", remaining)
        assert remaining == 0
        async with store.transaction():
            assert await batch(1000) == 0
        assert await kept_rows(installer, beta) == kept
        assert await core.fetchval("SELECT state FROM organization_plugin WHERE id=$1", target.installation) == "removing"
        print("Owner rollback, Beta, backup and concurrent commits passed")
