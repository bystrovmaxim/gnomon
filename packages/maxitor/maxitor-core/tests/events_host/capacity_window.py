"""Measure the fixed-rate part of a trial separately from warmup and drain."""

import asyncio
from datetime import timedelta
from time import monotonic

import asyncpg

from . import capacity

BASE = "/p/event_log/api/atlas"
ENTRIES = BASE + "/entries"
HISTORY = BASE + "/history/"
BARS = HISTORY + "event_log_bars"
RANGE = dict(from_at="2020-01-01T00:00:00.000000Z", to_at="2090-01-01T00:00:00.000000Z")


async def probe(reader, results):
    start = monotonic()
    rows = await reader.read(ENTRIES)
    results["entries"].append((monotonic() - start) * 1000)
    if not rows["entries"]:
        return
    start = monotonic()
    await reader.read(BARS, **RANGE, width=60)
    results["bars"].append((monotonic() - start) * 1000)


async def changes(conn):
    return await conn.fetchrow("""SELECT (SELECT count(*) FROM event_acceptances) AS ids,
        count(*) FILTER (WHERE resolution_code='delivered') AS delivered,
        count(*) FILTER (WHERE resolved_at IS NULL) AS depth
        FROM event_deliveries""")


async def pace(runtime, stats, rate, duration):
    start = monotonic()
    async with asyncio.TaskGroup() as tasks:
        for i in range(rate * duration):
            await asyncio.sleep(max(0, start + i / rate - monotonic()))
            tasks.create_task(stats.execute(runtime, i))
        await asyncio.sleep(max(0, start + duration - monotonic()))
    return start


async def backlog_samples(conn, stats, origin, rate, window, copies, ages):
    """Reconstruct queue sizes at the start, midpoint and end using PostgreSQL commit times."""
    seconds = 2 * window
    count = rate * seconds
    accepted = []
    completed = []
    pending = []
    unconfirmed = []
    rows = await conn.fetch(
        """
        SELECT pg_xact_commit_timestamp(a.xmin) AS entry,
               pg_xact_commit_timestamp(d.xmin) AS receipt
          FROM event_acceptances a JOIN event_deliveries d ON d.event_acceptance_id=a.id
         WHERE a.id=ANY($1::uuid[])""",
        list(stats.starts),
    )
    assert len(rows) == count * copies
    for elapsed in (0, window, seconds):
        at = origin + timedelta(seconds=elapsed)
        admitted = sum(r["entry"] <= at for r in rows)
        resolved = sum(r["receipt"] <= at for r in rows)
        accepted.append(admitted // copies if copies else 0)
        completed.append(resolved)
        waiting = [(at - r["entry"]).total_seconds() for r in rows if r["entry"] <= at < r["receipt"]]
        ages.extend(round(age, 3) for age in waiting)
        pending.append(admitted - resolved)
        unconfirmed.append(rate * elapsed - accepted[-1] if copies else 0)
    return accepted, completed, pending, unconfirmed


async def exercise(runtime, stats, conn, receivers, mode, rate, resources, window):
    copies = capacity.MODES[mode]

    async def drain(expected):
        async with asyncio.timeout(120):
            if runtime.sender:
                await runtime.sender.idle.wait()
            while len(stats.done) < expected * copies or (await changes(conn))["depth"]:
                await asyncio.sleep(0.025)

    await pace(runtime, stats, 2, capacity.WARMUP)
    await drain(2 * capacity.WARMUP)
    if "journal" in receivers:
        await probe(receivers["journal"], stats.reads)
    before = await changes(conn)
    stats.starts.clear()
    stats.confirmed.clear()
    stats.done.clear()
    stats.waits.clear()
    stats.actions.clear()
    stats.reads = {k: [] for k in capacity.READS}
    seconds = 2 * window
    count = rate * seconds
    ages = []
    alarms = set()

    async def monitor():
        tick = monotonic()
        for second in range(seconds):
            await asyncio.sleep(max(0, tick + second + 0.5 - monotonic()))
            if copies:
                sample = await resources["intake"].status(None)
                for queue in sample.queues:
                    ages.append(queue.age)
                    alarms.update(queue.alarms)
            if "journal" in receivers:
                await probe(receivers["journal"], stats.reads)

    async with asyncio.TaskGroup() as jobs:
        jobs.create_task(monitor())
        origin = await conn.fetchval("SELECT clock_timestamp()")
        start = await pace(runtime, stats, rate, seconds)
        end = start + seconds
        await drain(count)
        drained = monotonic()
    after = await changes(conn)
    assert not copies or len(stats.starts) == len(stats.confirmed) == count
    assert len(stats.done) == copies * count
    accepted, completed, pending, unconfirmed = await backlog_samples(
        conn, stats, origin, rate, window, copies, ages
    )
    refusals = timeouts = 0
    if runtime.sender:
        counts = runtime.sender.health.counts
        refusals = counts["limit"]
        timeouts = counts["confirmation_timeout"]
        assert not counts["refused"] and not counts["overloaded"]
    if copies:
        quiet = await resources["intake"].status(None)
        assert not quiet.queues
    for name, receiver in receivers.items():
        db = await asyncpg.connect(receiver.dsn)
        try:
            query = (
                "SELECT sum(accepted_count) FROM accepted_invitation_counts"
                if name == "notes"
                else "SELECT count(*) FROM event_log_entries"
            )
            assert await db.fetchval(query) == count + 2 * capacity.WARMUP
        finally:
            await db.close()
    return capacity.summarize(
        dict(
            mode=mode,
            rate=rate,
            seconds=seconds,
            actions=count,
            accepted=accepted[-1],
            completed=completed[-1],
            pending=pending,
            unconfirmed=unconfirmed,
            refusals=refusals,
            timeouts=timeouts,
            drained=after["depth"],
            drain_ms=round((drained - end) * 1000, 2),
            permanent_ids=after["ids"] - before["ids"],
            final_deliveries=after["delivered"] - before["delivered"],
            oldest_s=max(ages, default=0),
            action_ms=stats.actions,
            wait_ms=stats.waits,
            receipt_ms=[1000 * (stamp - stats.starts[key]) for key, stamp in stats.done],
            reads_ms=stats.reads if "journal" in receivers else {},
            alarms=sorted(alarms),
            confirmation_ms=capacity.distribution(
                [1000 * (stamp - stats.starts[key]) for key, stamp in stats.confirmed.items()]
            )
            if copies
            else None,
            payload_bytes=sorted(stats.sizes),
        )
    )
