"""Check an opaque anchor against the permitted revisions on every probe."""

from typing import cast

from maxitor_plugin_sdk.moments import MOMENT_PATTERN
from maxitor_plugin_sdk.roles import MemberRole
from pydantic import Field

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.context.ctx_constants import Ctx
from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox

from ..diagram_domain import DiagramDomain
from ..fixture_controller import FIXTURE, FixtureController


class ReadFollowAnchorParams(BaseParams):
    page: str = Field(min_length=1, max_length=200)
    anchor: str = Field(min_length=1, max_length=200)
    at: str | None = Field(default=None, pattern=MOMENT_PATTERN)


class ReadFollowAnchorResult(BaseResult):
    readable: bool


@meta(description="Check both the visible record and its original comparison", domain=DiagramDomain)
@check_roles(MemberRole)
@connection(FixtureController, key=FIXTURE, description="Private diagram snapshots")
class ReadFollowAnchorAction(BaseAction[ReadFollowAnchorParams, ReadFollowAnchorResult]):
    @summary_aspect("Resolve the opaque record at the requested moment")
    @context_requires(Ctx.User.user_id)
    async def probe_summary(
        self, params: ReadFollowAnchorParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> ReadFollowAnchorResult:
        store = cast(FixtureController, connections[FIXTURE])
        allowed = params.page == "/" and store.readable(str(ctx.get(Ctx.User.user_id)), params.anchor, params.at)
        return ReadFollowAnchorResult(readable=allowed)
