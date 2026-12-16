"""Inspect receipts before mutable routing and reserve a shared writer allowance."""

from datetime import UTC, datetime, timedelta
from typing import cast

from maxitor.core.extension_api.events import InspectParams, InspectResult, IntakeParams, IntakeResult
from maxitor_events.events_domain import EventsDomain
from maxitor_events.storage.events_storage import EventsStorage

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import GuestRole, check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


@meta(description="Inspect committed decisions and reserve the batch allowance", domain=EventsDomain)
@check_roles(GuestRole)
@connection(EventsStorage, key="events", description="Durable receipts and process-independent limits")
class InspectEventsAction(BaseAction[InspectParams, InspectResult]):
    @result_instance("batch", int, required=True)  # type: ignore[untyped-decorator]
    @result_instance("rate", int, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Read the validated profile limits")
    @context_requires("env.MAXITOR_EVENTS_MAX_BATCH", "env.MAXITOR_EVENTS_MAX_PER_SECOND")
    async def limits_aspect(
        self,
        params: InspectParams,
        state: BaseState,
        box: ToolsBox,
        connections: Connections,
        ctx: ContextView,
    ) -> dict[str, int]:
        _ = params, state, box, connections
        return {
            "batch": int(ctx.get("env.MAXITOR_EVENTS_MAX_BATCH")),
            "rate": int(ctx.get("env.MAXITOR_EVENTS_MAX_PER_SECOND")),
        }

    @summary_aspect("Return final decisions before checking any changeable subscription")
    async def reserve_summary(
        self,
        params: InspectParams,
        state: BaseState,
        box: ToolsBox,
        connections: Connections,
    ) -> InspectResult:
        _ = box
        store = cast(EventsStorage, connections["events"])
        maximum = cast(int, state["rate"])
        if len(params.ids) > cast(int, state["batch"]):
            return InspectResult(receipts=(), limited=True)
        now = datetime.now(UTC)
        async with store.durable():
            await store.prepare_day(now.date() + timedelta(days=1))
            if not params.ids:
                await store.verify_ownership()
                await store.prepare_day(now.date())
                pending = tuple(
                    IntakeParams(
                        id=row.id, writer=row.writer_key, release=row.writer_release, record=row.record, reason=None
                    )
                    for row in await store.pending()
                )
                return InspectResult(receipts=(), limited=False, pending=pending)
            saved = await store.existing(params.ids)
            receipts = tuple(
                IntakeResult(
                    id=row.id,
                    reason=row.reason
                    if (row.writer_key, row.writer_release) == (params.writer, params.release)
                    else "identity_conflict",
                )
                for row in saved
            )
            count = len(set(params.ids)) - len(saved)
            limited = count > maximum or (count > 0 and await store.reserve(params.writer, now, count, maximum) is None)
        return InspectResult(receipts=receipts, limited=limited)
