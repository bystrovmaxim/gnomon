"""Measure the local owner decision with independently admitted, then offline, consumers."""

import asyncio
import json
import os
import platform
import random
import statistics
import sys
from contextlib import AsyncExitStack
from datetime import UTC, datetime
from time import perf_counter
from unittest.mock import patch

from maxitor_plugin_sdk.references import (
    OWNER,
    GuardReferenceRemovalAction,
    GuardReferenceRemovalParams,
    ReferenceObject,
    ReferenceOwnerStorage,
    ReferenceOwnerStorageWrapper,
    ReferenceRefusalError,
)
from maxitor_plugin_sdk.roles import MemberRole

from aoa.action_machine.context import Context, UserInfo
from aoa.action_machine.resources.postgres import PostgresPool

from . import reference_build
from .reference_case import ReferenceCase, checked
from .reference_server import machine

SEED = 140
LINKS = 32
WARMUP = 100
SAMPLES = 1000


def distribution(samples):
    assert samples
    ordered = sorted(samples)
    return {"median_ms": round(statistics.median(ordered), 3), "p95_ms": round(ordered[(95 * len(ordered) - 1) // 100], 3)}


async def ordinary_access(case, item, target):
    from maxitor_notes.storage.notes_storage import NotesStorage

    with (
        patch.object(NotesStorage, "reference_targets", autospec=True) as locks,
        patch.object(NotesStorage, "reference_in_use", autospec=True) as holds,
    ):
        checked(await case.request("notes", "GET", f"/items/{item}/published"))
        await case.edit(item, target, "Only this text changes", 1)
        assert (await case.publish(item))["number"] == 2
        locks.assert_not_called()
        holds.assert_not_called()


async def populate(case, paths, contested):
    """Use signed requests for every live attachment. Stop each participant once its proof has settled."""
    item = await case.new_item()
    keys = [await case.add(item) for _ in range(LINKS + 16)]
    await case.publish(item)
    notes = [await case.resolve(key) for key in keys]
    protected = notes[:1 if contested else LINKS]
    for index, name in enumerate(paths):
        await case.start(name)
        for link in range(index, LINKS, len(paths)):
            source = await case.create(name, str(link + 1))
            await case.attach(name, source, protected[link % len(protected)])
        await case.drain(name)
        await case.participants.pop(name).aclose()
    await ordinary_access(case, item, notes[0])
    db = case.db["notes"]
    rows = await db.fetch(
        "SELECT consumer_organization_plugin_id, reference_target_id, protected_reference_state"
        " FROM protected_references WHERE organization_id=$1 AND protected_reference_state IN ('reserved','confirmed')",
        case.organization_id,
    )
    installed = {case.installations[name] for name in paths}
    assert len(installed) == len(paths)
    assert {row["consumer_organization_plugin_id"] for row in rows} == installed
    assert {str(row["reference_target_id"]) for row in rows} == {t["lifetime"] for t in protected}
    assert len(rows) == LINKS and all(row["protected_reference_state"] == "confirmed" for row in rows)
    assert set(case.participants) == {"notes"}
    return [ReferenceObject(**t) for t in protected], [ReferenceObject(**t) for t in notes[LINKS:]]


async def history(db, org):
    """A population of terminal history, never included in the live cohort or its counts."""
    await db.execute("""
        WITH archived AS (
            INSERT INTO reference_targets
                (id, organization_id, owner_organization_plugin_id, target_type, target_key, created_at, closed_at)
            SELECT gen_random_uuid(), t.organization_id, t.owner_organization_plugin_id, 'note',
                   gen_random_uuid()::text, now(), now()
            FROM (SELECT * FROM reference_targets WHERE organization_id=$1 LIMIT 1) t
            CROSS JOIN generate_series(1, 2048)
            RETURNING id
        )
        INSERT INTO protected_references
            (id, organization_id, reference_target_id, consumer_organization_plugin_id, reference_source_id,
             reference_slot_id, reference_attachment_id, reference_operation_id, protected_reference_state,
             source_type, source_key, relation, slot_key, created_at)
        SELECT gen_random_uuid(), $1, archived.id, live.consumer_organization_plugin_id, gen_random_uuid(),
               gen_random_uuid(), gen_random_uuid(), gen_random_uuid(), 'released', live.source_type,
               gen_random_uuid()::text, live.relation, live.slot_key, now()
        FROM archived CROSS JOIN (SELECT * FROM protected_references WHERE organization_id=$1 LIMIT 1) live
    """, org)
    await db.execute("ANALYZE protected_references")
    await db.execute("ANALYZE reference_targets")


async def index_plan(db, sql, args):
    """Explain the exact statement captured at the SDK storage boundary, with its actual arguments."""
    raw = await db.fetchval("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + sql, *args)
    nodes = [json.loads(raw)[0]["Plan"]]
    steps = []
    while nodes:
        node = nodes.pop()
        assert node["Node Type"] != "Seq Scan", node["Node Type"]
        if node.get("Relation Name"):
            assert node["Relation Name"] in {"protected_references", "reference_targets"}
        steps.append({k: node[k] for k in ("Node Type", "Index Name", "Actual Rows", "Shared Hit Blocks") if k in node})
        nodes.extend(node.get("Plans", ()))
    assert any("Index Name" in step for step in steps)
    return steps


async def sample_waits(db, role, finished):
    """Sample current lock waits on just this participant. Short waits may end between samples."""
    samples = []
    while not finished.is_set():
        rows = await db.fetch(
            "SELECT EXTRACT(EPOCH FROM (clock_timestamp() - l.waitstart)) * 1000 AS duration"
            " FROM pg_locks l JOIN pg_stat_activity a USING (pid)"
            " WHERE a.usename=$1 AND NOT l.granted AND l.waitstart IS NOT NULL", role,
        )
        samples.extend(float(row["duration"]) for row in rows)
        await asyncio.sleep(0.01)
    return {"samples": len(samples), "max_observed_ms": round(max(samples, default=0), 3)}


async def measure(case, groups, workers):
    """Rollback every attempt, including an allowed close, to hold target density constant."""
    host, org = case.host, case.organization_id
    connected = len(case.proxy.calls)
    db = case.db["notes"]
    await history(db, org)
    context = Context(user=UserInfo(user_id=str(host.users["admin"]), roles=(MemberRole,)))
    owner = case.installations["notes"]
    statements = {}
    took, locking = [], []
    rng = random.Random(SEED)

    async def worker(store, engine, queue, lane):
        action = GuardReferenceRemovalAction()
        wrapper = ReferenceOwnerStorageWrapper(store)
        served = blocked = 0
        while queue:
            refuse = queue.pop()
            targets = groups[0 if refuse else 1]
            target = targets[lane % len(targets)]
            params = GuardReferenceRemovalParams(
                organization_id=org, owner_organization_plugin_id=owner, target_type="note",
                targets=(target,), changed_at=datetime.now(UTC),
            )
            started = perf_counter()
            await store.open()
            await store.begin()
            try:
                result = await engine.run(context, action, params, {OWNER: wrapper})
                assert not refuse and result.closed == (target.lifetime,)
                served += 1
            except ReferenceRefusalError as error:
                assert refuse and error.reason == "reference_in_use"
                blocked += 1
            finally:
                await store.rollback()
                await store.close()
            took.append(1000 * (perf_counter() - started))
            lane += workers
        return served, blocked

    def trace(method, key):
        async def call(store, sql, params=None):
            if key == "hold" and "FROM reference_admissions" in sql:
                assert params[:2] == (org, owner)
                return await method(store, sql, params)
            statements.setdefault(key, (sql, params))
            started = perf_counter()
            result = await method(store, sql, params)
            if key == "lock":
                assert "FOR UPDATE" in sql
                locking.append(1000 * (perf_counter() - started))
            return result
        return call

    async with AsyncExitStack() as stack:
        for name, key in (("_fetch", "lock"), ("_fetchrow", "hold")):
            stack.enter_context(patch.object(ReferenceOwnerStorage, name, trace(getattr(ReferenceOwnerStorage, name), key)))
        # Use the same pool limits as Notes. Concurrent callers include time waiting for a connection.
        pool = await stack.enter_async_context(PostgresPool(host.dsn["notes"], min_size=1, max_size=10))
        stores = [ReferenceOwnerStorage(pool=pool) for _ in range(workers)]
        engines = [machine() for _ in stores]
        for size in (WARMUP, SAMPLES):
            took.clear()
            locking.clear()
            queue = [i % 5 != 0 for i in range(size)]
            rng.shuffle(queue)
            finished = asyncio.Event()
            sampler = asyncio.create_task(sample_waits(db, host.roles["notes"], finished))
            start = perf_counter()
            try:
                counts = await asyncio.gather(*(
                    worker(store, engines[i], queue, i) for i, store in enumerate(stores)
                ))
                elapsed = perf_counter() - start
            finally:
                finished.set()
                waits = await sampler
            assert sum(a for a, _ in counts) == size // 5
            assert sum(b for _, b in counts) == size * 4 // 5
            assert len(took) == len(locking) == size
    assert len(case.proxy.calls) == connected
    assert set(statements) == {"lock", "hold"}
    plans = {key: await index_plan(db, *statement) for key, statement in statements.items()}
    assert any(step.get("Index Name") == "protected_reference_target_state" for step in plans["hold"])
    return {
        "workers": workers, "pool_max": 10, "consumers": len(host.installations) - 1,
        "links": LINKS, "targets": len(groups[0]),
        "warmup": WARMUP, "completed": len(took), "allowed": sum(a for a, _ in counts),
        "refused": sum(b for _, b in counts), "retries": 0, "consumer_calls": 0, "ordinary_protection_reads": 0,
        "operations_per_second": round(len(took) / elapsed, 1), **distribution(took),
        "lock_wait": waits, "lock_statement_including_wait": distribution(locking), "plans": plans,
        "storage_bytes": await db.fetchval("SELECT pg_total_relation_size('protected_references')"),
        "history_rows": await db.fetchval("SELECT count(*) FROM protected_references WHERE protected_reference_state='released'"),
    }


async def check(root, host):
    """Install each cost variant once per cluster, with a fresh organization for every workload."""
    paths = await asyncio.to_thread(reference_build.variants, root, LINKS)
    cases = []
    with patch.object(sys, "path", [*(str(path.parent / "unpacked") for path in paths.values()), *sys.path]):
        for count in (1, LINKS):
            cohort = dict(list(paths.items())[:count])
            for workers in (1, 16):
                for contested in (True, False):
                    tenant = await host.variants(cohort, count=count, workers=workers, contested=contested)
                    async with ReferenceCase(root, tenant, owner_only=True) as case:
                        targets = await populate(case, cohort, contested)
                        # Return the idle HTTP pool before opening the measured owner pool under the same role.
                        await case.participants.pop("notes").aclose()
                        cases.append(await measure(case, targets, workers))
                        print(f"Verified {count} consumers, {workers} workers, {len(targets[0])} protected targets", flush=True)
    return {
        "seed": SEED, "machine": platform.machine(), "logical_cpus": os.cpu_count(),
        "postgres": await host.admin.fetchval("SHOW server_version"),
        "max_connections": int(await host.admin.fetchval("SHOW max_connections")),
        "scope": "Owner guard including connection checkout, BEGIN and ROLLBACK, with all consumers stopped",
        "cases": cases,
    }
