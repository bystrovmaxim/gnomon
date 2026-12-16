"""Read one page in descending delivery order at a single moment."""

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
from maxitor_event_log.cursor_controller import CURSORS, CursorController
from maxitor_event_log.entry_schema import EntrySchema
from maxitor_event_log.event_log_domain import EventLogDomain
from maxitor_event_log.journal_reader import journal_reader
from maxitor_event_log.storage.event_log_storage import JOURNAL, EventLogStorage


class ListEventEntriesParams(BaseParams):
    at: str | None = Field(default=None, pattern=MOMENT_PATTERN, description="Selected moment, or Now")
    cursor: str | None = Field(default=None, min_length=1, max_length=100, description="Continuation of this view")
    limit: int = Field(default=50, ge=1, le=100, description="Maximum number of entries")


class ListEventEntriesResult(BaseResult):
    entries: list[EntrySchema] = Field(description="Most recent events first")
    cursor: str | None = Field(description="Next page of this view")
    gaps: list[str] = Field(description="Enabled writers without capture")


@meta(description="Read the organization's event list at a moment", domain=EventLogDomain)
@journal_reader
@connection(EventLogStorage, key=JOURNAL, description="Versioned journal entries")
@connection(CursorController, key=CURSORS, description="Scoped continuations")
class ListEventEntriesAction(BaseAction[ListEventEntriesParams, ListEventEntriesResult]):
    @summary_aspect("Read one page and issue a continuation only if another row is visible")
    @context_requires("user.organization_id", "user.grant", "user.gaps")
    async def entries_summary(
        self,
        params: ListEventEntriesParams,
        state: BaseState,
        box: ToolsBox,
        connections: Connections,
        ctx: ContextView,
    ) -> ListEventEntriesResult:
        _ = state, box
        org = UUID(str(ctx.get("user.organization_id")))
        grant = str(ctx.get("user.grant"))
        cursors = cast(CursorController, connections[CURSORS])
        before = cursors.read(org, grant, params.at, params.cursor)
        rows = await cast(EventLogStorage, connections[JOURNAL]).entries(org, params.at, before, params.limit + 1)
        more = None
        if len(rows) > params.limit:
            more = cursors.issue(org, grant, params.at, rows[params.limit - 1].queue_position)
        return ListEventEntriesResult(
            entries=[EntrySchema.of(row) for row in rows[: params.limit]], cursor=more, gaps=list(ctx.get("user.gaps"))
        )
