"""One selected worker process with two independent delivery loops and daily maintenance."""

import asyncio
from collections.abc import Awaitable, Callable, Mapping
from datetime import UTC, datetime
from typing import Any

from maxitor.core.extension_api.delivery import TargetParams, TargetResult

from aoa.action_machine.context import Context, UserInfo
from aoa.action_machine.resources.postgres import PostgresPool
from aoa.action_machine.runtime.action_product_machine import ActionProductMachine
from maxitor_events.actions.deliver_events_action import DeliverEventsAction, DeliverParams
from maxitor_events.actions.maintain_partitions_action import MaintainParams, MaintainPartitionsAction
from maxitor_events.gateways.receiver_gateway import ReceiverGateway
from maxitor_events.settings import KEEP, validate
from maxitor_events.storage.events_storage import EventsStorage


async def run_worker(
    machine: ActionProductMachine,
    pool: PostgresPool,
    settings: Mapping[str, str],
    resolve: Callable[[TargetParams | None], Awaitable[TargetResult]],
    recheck: Callable[[], None],
) -> None:
    validate(settings)

    async def target(request: TargetParams) -> TargetResult:
        return await resolve(request)

    gateway = ReceiverGateway(target, recheck=recheck)

    async def run(action: Any, params: Any) -> Any:
        recheck()
        storage = EventsStorage(pool=pool)
        await storage.open()
        try:
            caller = Context(user=UserInfo(user_id="events", roles=()))
            connections: dict[str, Any] = {"events": storage}
            if isinstance(action, DeliverEventsAction):
                connections["receiver"] = gateway
            return await machine.run(caller, action, params, connections)
        finally:
            await storage.close()

    async def delivery() -> None:
        while True:
            result = await run(DeliverEventsAction(), DeliverParams(now=datetime.now(UTC)))
            if result.status == "idle":
                await asyncio.sleep(0.25)

    async def maintain() -> None:
        today = None
        while True:
            recheck()
            if (await resolve(None)).status != "ready":
                raise RuntimeError("core is not ready")
            day = datetime.now(UTC).date()
            if day != today:
                await run(MaintainPartitionsAction(), MaintainParams(today=day, keep_days=int(settings[KEEP])))
                today = day
            await asyncio.sleep(1)

    storage = EventsStorage(pool=pool)
    await storage.open()
    try:
        await storage.verify_ownership()
    finally:
        await storage.close()
    async with asyncio.TaskGroup() as jobs:
        jobs.create_task(maintain())
        for _ in range(2):
            jobs.create_task(delivery())
