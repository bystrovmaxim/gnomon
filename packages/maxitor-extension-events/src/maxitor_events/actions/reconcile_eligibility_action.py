"""End only the period that actually lost delivery authority."""

from datetime import UTC, datetime
from typing import cast

from maxitor.core.extension_api.delivery import EndPeriodParams, EndPeriodResult
from maxitor_events.events_domain import EventsDomain
from maxitor_events.storage.events_storage import EventsStorage

from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import GuestRole, check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


@meta(description="Reconcile a committed disablement, journal withdrawal or optional revocation", domain=EventsDomain)
@check_roles(GuestRole)
@connection(EventsStorage, key="events", description="Queue heads and ended periods")
class ReconcileEligibilityAction(BaseAction[EndPeriodParams, EndPeriodResult]):
    @summary_aspect("Resolve remaining positions from the ended period without contacting the plugin")
    async def reconcile_summary(self, params: EndPeriodParams, state: BaseState, box: ToolsBox, connections: Connections) -> EndPeriodResult:
        _ = state, box
        store = cast(EventsStorage, connections["events"])
        count = 0
        async with store.durable():
            queue = await store.find_queue(params.organization, params.subscriber)
            if queue:
                head = await store.lock_head(queue)
                if not head:
                    raise ValueError("missing delivery head")
                now = datetime.now(UTC)
                if params.periods:
                    count = await store.revoke_periods(queue.id, params.periods, now)
                elif params.since is not None:
                    count = await store.end_period(queue.id, params.since, params.grant, now)
                if count:
                    await store.advance(head, now)
        return EndPeriodResult(resolved=count, periods=params.periods)
