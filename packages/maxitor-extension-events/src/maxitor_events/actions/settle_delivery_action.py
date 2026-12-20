"""Settle only the exact authorized attempt still at the head of its queue."""

from datetime import UTC, date, datetime
from typing import Literal, cast
from uuid import UUID

import httpx
from maxitor.core.extension_api.delivery import TargetParams
from maxitor_events.datamodel.events.event_delivery import EventDeliveryCoreEntity
from maxitor_events.datamodel.events.event_queue import EventQueueCoreEntity
from maxitor_events.datamodel.events.event_queue_head import EventQueueHeadCoreEntity
from maxitor_events.events_domain import EventsDomain
from maxitor_events.gateways.receiver_gateway import ReceiverGateway
from maxitor_events.storage.events_storage_wrapper import EventsStorageWrapper
from pydantic import Field

from aoa.action_machine.domain import AssociationOne
from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import GuestRole, check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class SettleDeliveryParams(BaseParams):
    queue: UUID = Field(description="Claimed queue")
    head: UUID = Field(description="Locked queue head")
    position: int = Field(description="Expected first unresolved position")
    event_id: UUID = Field(description="Original acceptance identity")
    delivery_id: UUID = Field(description="Original delivery identity")
    accepted_day: date = Field(description="Original delivery partition")
    attempt_id: UUID | None = Field(description="Expected current dispatch identity, if any")
    target: TargetParams = Field(description="Original authority to verify at settlement")
    sent: bool = Field(description="The transport consumed this request under the shared guard")
    outcome: str = Field(description="Safe category from the authority check or receiver")
    now: datetime = Field(description="Lower bound on the settlement time")


class DeliverResult(BaseResult):
    status: Literal["idle", "delivered", "retry", "ineligible", "revoked"] = Field(
        description="Durable outcome of this claim"
    )
    delay: int = Field(default=0, description="Retry delay in seconds")


@meta(description="Revalidate a claimed position and record the guarded outcome", domain=EventsDomain)
@check_roles(GuestRole)
@connection(EventsStorageWrapper, key="events", description="Settlement on the owner's locked queue")
@connection(ReceiverGateway, key="receiver", description="Current authorization without another dispatch")
class SettleDeliveryAction(BaseAction[SettleDeliveryParams, DeliverResult]):
    @result_instance("item", EventDeliveryCoreEntity, required=False)  # type: ignore[untyped-decorator]
    @regular_aspect("Ignore a superseded attempt or a position already resolved under another guard")
    async def identity_aspect(self, params: SettleDeliveryParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, EventDeliveryCoreEntity]:
        _ = state, box
        store = cast(EventsStorageWrapper, connections["events"])
        queue = EventQueueCoreEntity.partial(id=params.queue)
        current = await store.unresolved(queue, params.position)
        if not current:
            return {}
        (item,) = current
        if (item.id, item.accepted_day, item.event_acceptance.id, item.attempt_id) != (
            params.delivery_id,
            params.accepted_day,
            params.event_id,
            params.attempt_id,
        ):
            return {}
        return {"item": item}

    @result_instance("item", EventDeliveryCoreEntity, required=False)  # type: ignore[untyped-decorator]
    @result_instance("outcome", str, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Verify the same authority again before accepting a reply")
    async def authorization_aspect(self, params: SettleDeliveryParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, object]:
        _ = box
        if "item" not in state:
            return {"outcome": "idle"}
        gateway = cast(ReceiverGateway, connections["receiver"])
        outcome = params.outcome
        gateway.current()
        if params.sent:
            try:
                authority = await gateway.resolve(params.target.model_copy(update={"settlement": True}))
                if authority.status != "ready":
                    outcome = authority.status
            except (httpx.HTTPError, OSError):
                outcome = "unavailable"
        gateway.current()
        return {"item": state["item"], "outcome": outcome}

    @summary_aspect("Record the receipt, the exact closure or a bounded retry with failure evidence")
    async def settle_summary(self, params: SettleDeliveryParams, state: BaseState, box: ToolsBox, connections: Connections) -> DeliverResult:
        _ = box
        store = cast(EventsStorageWrapper, connections["events"])
        outcome = cast(str, state["outcome"])
        if outcome == "idle":
            return DeliverResult(status="idle")
        item = cast(EventDeliveryCoreEntity, state["item"])
        at = max(datetime.now(UTC), params.now)
        head = EventQueueHeadCoreEntity.partial(
            id=params.head, event_queue=AssociationOne(id=params.queue), acknowledged_mark=params.position
        )
        if outcome == "ended":
            await store.end_period(params.queue, item.enabled_since, item.grant_generation, at)
            await store.advance(head, at)
            return DeliverResult(status="ineligible")
        if outcome == "revoked" and item.optional_period_id is not None:
            await store.revoke_periods(params.queue, (item.optional_period_id,), at)
            await store.advance(head, at)
            return DeliverResult(status="revoked")
        if outcome == "delivered" and params.sent:
            await store.finish(item, at, "delivered")
            await store.advance(head, at)
            return DeliverResult(status="delivered")
        delay = min(3600, 1 << min(item.attempts, 12))
        await store.retry(item, at, outcome, delay, failed_send=params.sent and params.outcome != "delivered")
        return DeliverResult(status="retry", delay=delay)
