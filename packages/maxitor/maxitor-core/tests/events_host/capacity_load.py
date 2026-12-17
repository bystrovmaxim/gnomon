"""Open-loop load through AOA, the core service, the worker and signed plugin receivers."""

import asyncio
import json
import secrets
from contextlib import AsyncExitStack
from importlib.metadata import version
from time import monotonic
from uuid import uuid4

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
from .capacity_window import exercise
from .controls import Actor
from .scenario import ack, fresh, host, plugin_db, registry, web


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
