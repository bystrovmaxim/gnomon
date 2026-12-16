"""Open-loop load through AOA, the core service, the worker and signed plugin receivers."""

import asyncio
import json
import secrets
from contextlib import AsyncExitStack
from datetime import timedelta
from importlib.metadata import version
from time import monotonic
from uuid import uuid4

import asyncpg
from maxitor.core.domains import OrganizationDomain
from maxitor.core.events import InvitationAcceptedEvent
from maxitor_plugin_sdk.core_target import select_core
from maxitor_plugin_sdk.events.machine import EventMachine
from maxitor_plugin_sdk.events.projection import canonical
from maxitor_plugin_sdk.events.sender import Sender
from maxitor_plugin_sdk.events.writer_settings import WriterSettings
from worker_fixture import Worker

from aoa.action_machine.context import Context, UserInfo
from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import GuestRole, check_roles
from aoa.action_machine.intents.emits import emits
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.logging import Channel
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.resources.postgres import PostgresPool
from aoa.action_machine.runtime.tools_box import ToolsBox

from . import capacity, journal
from .controls import Actor
from .scenario import ack, fresh, host, plugin_db, registry, web

BASE = "/p/event_log/api/atlas"
ENTRIES = BASE + "/entries"
HISTORY = BASE + "/history/"
BARS = HISTORY + "event_log_bars"
POINTS = HISTORY + "list_event_milestones"
CARD = HISTORY + "event_milestone_card"
RANGE = dict(from_at="2020-01-01T00:00:00.000000Z", to_at="2090-01-01T00:00:00.000000Z")


class InvitationParams(BaseParams):
    number: int


class RecordedResult(BaseResult):
    number: int


@meta(description="Record a synthetic invitation without membership changes", domain=OrganizationDomain)
@check_roles(GuestRole)
class RecordInvitationAction(BaseAction[InvitationParams, RecordedResult]):
    @summary_aspect("Emit the same public invitation in each trial")
    @emits(InvitationAcceptedEvent)
    async def invitation_summary(
        self, params: InvitationParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> RecordedResult:
        event = InvitationAcceptedEvent(
            organization_id=host.ORG,
            invitation_id=str(uuid4()),
            user_id=str(uuid4()),
            account_id=str(uuid4()),
            is_admin=False,
        )
        await box.info(Channel.business, "Accepted invitation", event)
        return RecordedResult(number=params.number)


class Receiver:
    def __init__(self, root, dsn, grant=None):
        self.actor = Actor(root, "read.py" if grant else "notes_load.py", dsn=dsn, grant=grant)
        self.lock = asyncio.Lock()
        self.dsn = dsn

    def exchange(self, command):
        process = self.actor.process
        process.stdin.write(json.dumps(command) + "\n")
        process.stdin.flush()
        line = process.stdout.readline()
        if not line:
            self.actor.wait()
            raise RuntimeError("Receiver stopped")
        return json.loads(line)

    async def request(self, op, **command):
        async with self.lock:
            async with asyncio.timeout(90):
                result = await asyncio.to_thread(self.exchange, dict(op=op, **command))
        if result["status"] != 200:
            raise AssertionError((op, result["status"]))
        return json.loads(result["body"])

    async def read(self, path, **params):
        return await self.request("read", path=path, params=params)


async def probe(reader, results):
    start = monotonic()
    rows = await reader.read(ENTRIES)
    results["entries"].append((monotonic() - start) * 1000)
    if not rows["entries"]:
        return
    row = rows["entries"][0]
    for name, path, query in (
        ("milestones", POINTS, RANGE),
        ("bars", BARS, dict(**RANGE, width=60)),
        ("card", CARD, dict(id=row["id"], at=row["saved_at"])),
    ):
        start = monotonic()
        await reader.read(path, **query)
        results[name].append((monotonic() - start) * 1000)


class Observation:
    """Timestamp successful responses independently of issuance and the drain period."""

    def __init__(self, client):
        self.client = client
        self.starts = {}
        self.confirmed = {}
        self.done = []
        self.waits = []
        self.actions = []
        self.sizes = set()
        self.reads = {k: [] for k in capacity.READS}

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        pass

    async def health(self, sample):
        return await self.client.health(sample)

    async def submit(self, rows):
        result = await self.client.submit(rows)
        if result.is_success:
            for item in result.json()["results"]:
                if item["status"] == "accepted":
                    self.confirmed[item["id"]] = monotonic()
        return result

    def observe(self, sender):
        append = sender.append

        async def timed(row):
            self.sizes.add(len(canonical(row)))
            self.starts[row["id"]] = monotonic()
            await append(row)
            self.waits.append((monotonic() - self.starts[row["id"]]) * 1000)

        sender.append = timed

    async def execute(self, runtime, number):
        ctx = Context(user=UserInfo(user_id="web", roles=()))
        start = monotonic()
        result = await runtime.machine.run(ctx, RecordInvitationAction(), InvitationParams(number=number), {})
        assert result.number == number
        self.actions.append((monotonic() - start) * 1000)


async def consume(database, receivers, stats, stop, pool):
    async def receive(request):
        row = json.loads(request.content)
        key = "notes" if row.get("envelope_kind") == "named" else "journal"
        reply = await receivers[key].request("deliver", row=row)
        assert reply == {"id": row["id"], "received": True}
        stats.done.append((row["id"], monotonic()))
        return ack(row)

    worker = Worker(database, receive, pool=pool)
    while not stop.is_set():
        step = await worker.step()
        if step.status == "idle":
            await asyncio.sleep(capacity.IDLE_SECONDS)
        elif step.status != "delivered":
            raise RuntimeError("Unexpected delivery result: " + step.status)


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


async def trial(root, state, settings, mode, rate, window=capacity.WINDOW):
    async with fresh(root, state, "load", track_commits=True) as (database, conn, _), AsyncExitStack() as stack:
        key = secrets.token_hex(24)
        resources = {}
        receivers = {}
        contract = select_core(version("maxitor")).writer.contract
        if mode != "disabled":
            await journal.subscribe_notes(root, conn)
            for plugin in ("notes", "journal") if mode == "journal" else ("notes",):
                dsn = await asyncio.to_thread(
                    plugin_db, root, database, "event_log" if plugin == "journal" else "notes"
                )
                grant = str(await registry.grant(conn)) if plugin == "journal" else None
                receivers[plugin] = Receiver(root, dsn, grant)
                stack.callback(receivers[plugin].actor.kill)
            plugin_pool = await stack.enter_async_context(
                PostgresPool(database["app"], min_size=1, max_size=capacity.CORE_CONNECTIONS)
            )
            worker_pool = await stack.enter_async_context(
                PostgresPool(database["ext_events"], min_size=1, max_size=capacity.WORKER_CONNECTIONS)
            )
            client = await stack.enter_async_context(
                host.service(database, resources=resources, plugin_pool=plugin_pool, **web(key), **settings)
            )
            options = WriterSettings("core/web", "http://core", key)
        else:
            client = options = None
        stats = Observation(client)
        stop = asyncio.Event()
        async with EventMachine(contract, options, intake=stats) as runtime, asyncio.TaskGroup() as jobs:
            if runtime.sender:
                stats.observe(runtime.sender)
                for _ in range(2):
                    jobs.create_task(consume(database, receivers, stats, stop, worker_pool))
            try:
                return await exercise(runtime, stats, conn, receivers, mode, rate, resources, window)
            finally:
                stop.set()


async def limits(root, state, settings):
    """Separate a fixed rejection from a busy worker. Retry the same original id."""
    async with fresh(root, state, "limits") as (db, conn, _):
        resources = {}
        cap = {**settings, "MAXITOR_EVENTS_MAX_PER_SECOND": "1"}
        async with host.service(db, resources=resources, **cap) as client:
            batch = int(settings["MAXITOR_EVENTS_MAX_BATCH"]) + 1
            assert (await client.submit([host.fact() for _ in range(batch)])).status_code == 429
            sender = Sender("load", client)
            first, second = host.fact(), host.fact()
            assert (await client.submit([first])).is_success
            future = sender.submit(second)
            assert await sender.step() > 0 and not future.done()
            await sender.report()
            alarm = (await resources["intake"].status(None)).writers[0]
            assert "limit" in alarm.alarms and alarm.limit_refusals == 1
            await asyncio.sleep(1.1)
            assert await sender.step() == 0 and future.done()
            await sender.report()
            recovered = (await resources["intake"].status(None)).writers[0]
            assert not recovered.alarms and not recovered.pending_bytes
            found = await conn.fetch("SELECT id::text FROM event_submissions ORDER BY position")
            assert [row[0] for row in found] == [first["id"], second["id"]]
            return dict(
                rejected_batch=batch,
                rate=1,
                status=429,
                alarms=alarm.alarms,
                after=recovered.alarms,
                confirmed=len(found),
                pending=sender.pending,
            )
