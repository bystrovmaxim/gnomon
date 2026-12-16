"""Return every saved event in the interval in opening order."""

from typing import cast
from uuid import UUID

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


class ListEventMilestonesParams(BaseParams):
    from_at: str = Field(pattern=MOMENT_PATTERN, description="Exclusive beginning")
    to_at: str = Field(pattern=MOMENT_PATTERN, description="Inclusive end")


class ListEventMilestonesResult(BaseResult):
    milestones: list[dict[str, str]] = Field(description="One stable point per stored event")


@meta(description="Return every saved event in the interval in opening order", domain=EventLogDomain)
@journal_reader
@connection(EventLogStorage, key=JOURNAL, description="Journal results")
class ListEventMilestonesAction(BaseAction[ListEventMilestonesParams, ListEventMilestonesResult]):
    @summary_aspect("Return every saved event in the interval in opening order")
    @context_requires("user.organization_id")
    async def milestones_summary(
        self,
        params: ListEventMilestonesParams,
        state: BaseState,
        box: ToolsBox,
        connections: Connections,
        ctx: ContextView,
    ) -> ListEventMilestonesResult:
        _ = state, box
        org = UUID(str(ctx.get("user.organization_id")))
        storage = cast(EventLogStorage, connections[JOURNAL])
        rows = await storage.openings(org, params.from_at, params.to_at)
        return ListEventMilestonesResult(
            milestones=[
                {
                    "id": str(row.id),
                    "at": row.saved_at,
                    "ref": f"#{row.queue_position}",
                    "title": f"{row.writer_key} · {row.event_name}",
                    "kind": "core_event" if row.writer_key == "core" else "plugin_event",
                }
                for row in rows
            ]
        )
