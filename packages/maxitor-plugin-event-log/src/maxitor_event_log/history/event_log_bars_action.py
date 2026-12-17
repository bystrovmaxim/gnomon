"""Count journal versions opened in each time bar."""

from typing import cast
from uuid import UUID

from maxitor_plugin_sdk.history import Bar, Version, bars_of
from maxitor_plugin_sdk.moments import MOMENT_PATTERN
from pydantic import Field

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox
from maxitor_event_log.event_log_domain import EventLogDomain
from maxitor_event_log.journal_reader import journal_reader
from maxitor_event_log.storage.event_log_storage import JOURNAL, EventLogStorage


class EventLogBarsParams(BaseParams):
    from_at: str = Field(pattern=MOMENT_PATTERN, description="Exclusive beginning")
    to_at: str = Field(pattern=MOMENT_PATTERN, description="Inclusive end")
    width: int = Field(ge=1, le=2592000, description="Seconds in a bar")


class EventLogBarsResult(BaseResult):
    bars: list[Bar] = Field(description="Bars with additions")


@meta(description="Count journal versions opened in each time bar", domain=EventLogDomain)
@journal_reader
@connection(EventLogStorage, key=JOURNAL, description="Journal results")
class EventLogBarsAction(BaseAction[EventLogBarsParams, EventLogBarsResult]):
    @summary_aspect("Count journal versions opened in each time bar")
    @context_requires("user.organization_id")
    async def bars_summary(
        self, params: EventLogBarsParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> EventLogBarsResult:
        _ = state, box
        org = UUID(str(ctx.get("user.organization_id")))
        storage = cast(EventLogStorage, connections[JOURNAL])
        rows = await storage.openings(org, params.from_at, params.to_at)
        versions = [Version(str(row.id), row.saved_at, None) for row in rows]
        return EventLogBarsResult(bars=bars_of(versions, params.from_at, params.to_at, params.width))
