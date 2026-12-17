"""Deliver at most one owned due position, with no lock on the append counter."""

from datetime import UTC, datetime
from typing import Literal, cast

import httpx
from maxitor.core.extension_api.delivery import TargetParams
from maxitor_events.datamodel.events.event_queue import EventQueueCoreEntity
from maxitor_events.events_domain import EventsDomain
from maxitor_events.gateways.receiver_gateway import ReceiverGateway
from maxitor_events.storage.events_storage import EventsStorage
from pydantic import Field

from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import GuestRole, check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class DeliverParams(BaseParams):
    now: datetime = Field(description="Current UTC instant at the start of this tick")


class DeliverResult(BaseResult):
    status: Literal["idle", "delivered", "retry", "ineligible"] = Field(description="Durable outcome of this claim")
    delay: int = Field(default=0, description="Retry delay in seconds")


@meta(description="Deliver the first unlocked queue head under its installation guard", domain=EventsDomain)
@check_roles(GuestRole)
@connection(EventsStorage, key="events", description="Private subscriber queues")
@connection(ReceiverGateway, key="receiver", description="Worker-only delivery authorization and bounded HTTP calls")
class DeliverEventsAction(BaseAction[DeliverParams, DeliverResult]):
    @result_instance("queues", list, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("List due queues without blocking submissions or another worker")
    async def due_aspect(
        self, params: DeliverParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, list[EventQueueCoreEntity]]:
        _ = state, box
        cast(ReceiverGateway, connections["receiver"]).current()
        return {"queues": await cast(EventsStorage, connections["events"]).due(params.now)}

    @summary_aspect("Recheck ownership, resolve the current route and commit only the matching reply")
    async def deliver_summary(
        self, params: DeliverParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> DeliverResult:
        _ = box
        store = cast(EventsStorage, connections["events"])
        gateway = cast(ReceiverGateway, connections["receiver"])
        for queue in cast(list[EventQueueCoreEntity], state["queues"]):
            async with store.durable():
                head = await store.lock_head(queue, worker=True)
                if not head:
                    continue
                pending = await store.unresolved(queue, head.acknowledged_mark)
                if not pending or pending[0].next_attempt_at > params.now:
                    continue
                item = pending[0]
                source = item.event_acceptance.entity
                if not source:
                    raise ValueError("unverified event source")
                request = TargetParams(
                    organization=queue.organization_id,
                    subscriber=queue.subscriber_key,
                    since=item.enabled_since,
                    grant=item.grant_generation,
                    writer=source.writer_key,
                    event=item.event_name,
                    channel=str(item.channel.id),
                    level=str(item.level.id),
                    kind=cast(Literal["named", "any", "journal"], item.envelope_kind),
                    written_at=item.written_at,
                )
                gateway.current()
                try:
                    target = await gateway.resolve(request)
                    outcome = (
                        target.status
                        if target.status != "ready"
                        else await gateway.send(target, item.body, head.acknowledged_mark)
                    )
                except (httpx.HTTPError, OSError):
                    outcome = "unavailable"
                gateway.current()
                at = max(datetime.now(UTC), params.now)
                if outcome == "ended":
                    await store.end_period(queue.id, item.enabled_since, item.grant_generation, at)
                    await store.advance(head, at)
                    return DeliverResult(status="ineligible")
                if outcome == "delivered":
                    await store.finish(item, at, "delivered")
                    await store.advance(head, at)
                    return DeliverResult(status="delivered")
                delay = min(3600, 1 << min(item.attempts, 12))
                await store.retry(item, at, outcome, delay)
                return DeliverResult(status="retry", delay=delay)
        return DeliverResult(status="idle")
