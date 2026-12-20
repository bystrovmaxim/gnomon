"""Dispatch one due position and wait without holding a database transaction."""

from contextlib import AsyncExitStack
from datetime import UTC, datetime
from typing import Literal, cast
from uuid import uuid4

import httpx
from maxitor.core.extension_api.delivery import TargetParams
from maxitor_events.actions.settle_delivery_action import DeliverResult, SettleDeliveryAction, SettleDeliveryParams
from maxitor_events.datamodel.events.event_queue import EventQueueCoreEntity
from maxitor_events.events_domain import EventsDomain
from maxitor_events.gateways.receiver_gateway import ReceiverGateway
from maxitor_events.storage.events_storage import EventsStorage
from pydantic import Field

from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import GuestRole, check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class DeliverParams(BaseParams):
    now: datetime = Field(description="Current UTC instant at the start of this tick")


@meta(description="Deliver the first unclaimed queue head under its installation guard", domain=EventsDomain)
@check_roles(GuestRole)
@depends(
    SettleDeliveryAction,
    mode=UseCase.extend,
    description="Settle denied lookups and dispatched replies under the head lock",
)
@connection(EventsStorage, key="events", description="Private subscriber queues")
@connection(ReceiverGateway, key="receiver", description="Worker-only delivery authorization and bounded HTTP calls")
class DeliverEventsAction(BaseAction[DeliverParams, DeliverResult]):
    @result_instance("queues", list, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("List due queues without blocking submissions or another worker")
    async def due_aspect(self, params: DeliverParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, list[EventQueueCoreEntity]]:
        _ = state, box
        cast(ReceiverGateway, connections["receiver"]).current()
        return {"queues": await cast(EventsStorage, connections["events"]).due(params.now)}

    @summary_aspect("Keep only the session claim between transport handoff and guarded settlement")
    async def deliver_summary(self, params: DeliverParams, state: BaseState, box: ToolsBox, connections: Connections) -> DeliverResult:
        store = cast(EventsStorage, connections["events"])
        gateway = cast(ReceiverGateway, connections["receiver"])
        for queue in cast(list[EventQueueCoreEntity], state["queues"]):
            async with AsyncExitStack() as scope:
                async with store.durable():
                    head = await store.lock_head(queue, worker=True)
                    if not head or not await scope.enter_async_context(store.claim(queue.id, head.acknowledged_mark)):
                        continue
                    pending = await store.unresolved(queue, head.acknowledged_mark)
                    if not pending or pending[0].next_attempt_at > params.now:
                        continue
                    (item,) = pending
                    source = item.event_acceptance.entity
                    if not source:
                        raise ValueError("unverified event source")
                    request = TargetParams(
                        organization=queue.organization_id,
                        subscriber=queue.subscriber_key,
                        since=item.enabled_since,
                        grant=item.grant_generation,
                        writer=source.writer_key,
                        writer_release=item.writer_release,
                        event=item.event_name,
                        channel=str(item.channel.id),
                        level=str(item.level.id),
                        kind=cast(Literal["named", "any", "journal"], item.envelope_kind),
                        written_at=item.written_at,
                        optional_period_id=item.optional_period_id,
                        receiver=item.receiver,
                    )
                    gateway.current()
                    call = None
                    attempt = item.attempt_id
                    outcome: str = "unavailable"
                    try:
                        target = await gateway.resolve(request)
                        gateway.current()
                        if target.status == "ready":
                            call = await scope.enter_async_context(
                                gateway.dispatch(target, item.body, head.acknowledged_mark)
                            )
                        else:
                            outcome = target.status
                    except (httpx.HTTPError, OSError):
                        outcome = "unavailable"
                    gateway.current()
                    if call:
                        attempt = uuid4()
                        await store.dispatched(item, attempt, max(datetime.now(UTC), params.now))
                    claim = SettleDeliveryParams(
                        queue=queue.id,
                        head=head.id,
                        position=item.position,
                        event_id=item.event_acceptance.id,
                        delivery_id=item.id,
                        accepted_day=item.accepted_day,
                        attempt_id=attempt,
                        target=request,
                        sent=call is not None,
                        outcome=outcome,
                        now=params.now,
                    )
                    if not call:
                        return await box.run(SettleDeliveryAction, claim, connections)
                reply = await gateway.outcome(call)
                async with store.durable():
                    current = await store.lock_head(queue, worker=True)
                    if not current or (current.id, current.acknowledged_mark) != (head.id, item.position):
                        return DeliverResult(status="idle")
                    return await box.run(SettleDeliveryAction, claim.model_copy(update={"outcome": reply}), connections)
        return DeliverResult(status="idle")
