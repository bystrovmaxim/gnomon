"""Read a single diagram with its revision context."""

from typing import Any, Literal, cast

from maxitor_plugin_sdk.roles import MemberRole

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.context.ctx_constants import Ctx
from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox

from ..diagram_domain import DiagramDomain
from ..fixture_controller import FIXTURE, DiagramRefusalError, FixtureController
from ..read_params import ReadParams


class ReadDiagramParams(ReadParams):
    op: Literal["sidebar", "domains", "kinds", "entities", "events", "lifecycle", "useCases",
                "overview", "area", "changes", "compare", "inside"]


class ReadDiagramResult(BaseResult):
    revisions: str
    value: dict[str, Any] | list[Any]


@meta(description="Read an authorized diagram fragment", domain=DiagramDomain)
@check_roles(MemberRole)
@connection(FixtureController, key=FIXTURE, description="Private diagram snapshots")
class ReadDiagramAction(BaseAction[ReadDiagramParams, ReadDiagramResult]):
    @result_instance("points", str, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Resolve the ordered moments and require every revision")
    @context_requires(Ctx.User.user_id)
    async def revisions_aspect(
        self, params: ReadDiagramParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> dict[str, Any]:
        store = cast(FixtureController, connections[FIXTURE])
        points = store.resolve(str(ctx.get(Ctx.User.user_id)), params.at, params.against, params.mode, params.side)
        if params.side == "union" and params.op not in ("area", "overview"):
            raise DiagramRefusalError(422)
        return {"points": points}

    @summary_aspect("Return only the requested diagram at its exact origin")
    @context_requires(Ctx.User.user_id)
    async def fragment_summary(
        self, params: ReadDiagramParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> ReadDiagramResult:
        store = cast(FixtureController, connections[FIXTURE])
        points = str(state["points"])
        value = store.fragment(str(ctx.get(Ctx.User.user_id)), points, params.family, params.op, params.side, params.key)
        return ReadDiagramResult(revisions=points, value=value)
