"""Read a visible journal point as standard history blocks."""

from typing import cast
from uuid import UUID

from maxitor_plugin_sdk.moments import MOMENT_PATTERN
from pydantic import Field

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.exceptions.access_denied import AccessDenied
from aoa.action_machine.intents.access_control import FORBIDDEN_OBJECT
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


class EventMilestoneCardParams(BaseParams):
    id: UUID = Field(description="Original event id")
    at: str | None = Field(default=None, pattern=MOMENT_PATTERN, description="Selected moment or Now")


class EventMilestoneCardResult(BaseResult):
    blocks: list[dict[str, str | list[list[str]]]] = Field(description="Literal title and reviewed text fields")


@meta(description="Read a visible journal point as standard history blocks", domain=EventLogDomain)
@journal_reader
@connection(EventLogStorage, key=JOURNAL, description="Journal results")
class EventMilestoneCardAction(BaseAction[EventMilestoneCardParams, EventMilestoneCardResult]):
    @summary_aspect("Read a visible journal point as standard history blocks")
    @context_requires("user.organization_id")
    async def card_summary(
        self,
        params: EventMilestoneCardParams,
        state: BaseState,
        box: ToolsBox,
        connections: Connections,
        ctx: ContextView,
    ) -> EventMilestoneCardResult:
        _ = state, box
        org = UUID(str(ctx.get("user.organization_id")))
        storage = cast(EventLogStorage, connections[JOURNAL])
        row = await storage.visible_entry(org, params.at, params.id)
        if not row:
            raise AccessDenied(FORBIDDEN_OBJECT)
        fields = [
            ["Source", row.writer_key],
            ["Event", row.event_name],
            ["Written", row.source_time],
            ["Saved", row.saved_at],
            ["Channel", row.channel_code],
            ["Level", row.level_code],
        ]
        detail = row.detail
        if detail:
            fields.append(["Item", str(detail.item_id)])
            if detail.old_title is not None:
                fields.append(["Previous title", detail.old_title])
            fields.append(["Title", detail.title])
        return EventMilestoneCardResult(blocks=[{"title": row.event_name}, {"fields": fields}])
