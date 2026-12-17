"""One selected worker process with two independent delivery loops and daily maintenance."""

import asyncio
import logging
from collections.abc import Awaitable, Callable, Mapping
from datetime import UTC, datetime
from typing import Any

from maxitor.core.extension_api.delivery import TargetParams, TargetResult
from maxitor.core.extension_api.inspect_status_params import InspectStatusParams

from aoa.action_machine.context import Context, UserInfo
from aoa.action_machine.context.env_decorator import env
from aoa.action_machine.resources.postgres import PostgresPool
from aoa.action_machine.runtime.action_product_machine import ActionProductMachine
from maxitor_events.actions.deliver_events_action import DeliverEventsAction, DeliverParams
from maxitor_events.actions.inspect_delivery_status_action import InspectDeliveryStatusAction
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
    worker_context = type("DeliveryContext", (Context,), {})
    for key, value in settings.items():
        env(key, value)(worker_context)

    async def target(request: TargetParams) -> TargetResult:
        return await resolve(request)

    gateway = ReceiverGateway(target, recheck=recheck)

    async def run(action: Any, params: Any) -> Any:
        recheck()
        storage = EventsStorage(pool=pool)
        await storage.open()
        try:
            caller = worker_context(user=UserInfo(user_id="events", roles=()))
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

    async def observe() -> None:
        log = logging.getLogger(__name__)
        previous: set[tuple[str, ...]] = set()
        while True:
            status = await run(InspectDeliveryStatusAction(), InspectStatusParams(organization=None))
            alerts: set[tuple[str, ...]] = set()
            for row in status.queues:
                if row.alarms:
                    alerts.add(("queue", str(row.organization), row.subscriber))
                log.log(logging.WARNING if row.alarms else logging.INFO, "events queue %s", row.model_dump_json())
            for signal in status.writers:
                if signal.alarms:
                    alerts.add(("process", signal.writer, signal.process))
                log.log(
                    logging.WARNING if signal.alarms else logging.INFO, "events writer %s", signal.model_dump_json()
                )
            for recovered in previous - alerts:
                log.info("events recovered %s", recovered)
            previous = alerts
            await asyncio.sleep(15)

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
        jobs.create_task(observe())
        for _ in range(2):
            jobs.create_task(delivery())
