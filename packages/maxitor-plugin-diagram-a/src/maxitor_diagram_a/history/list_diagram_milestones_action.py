"""Offer only the graph milestones this reader can open."""

from datetime import datetime
from typing import Any, Literal, cast

from maxitor_plugin_sdk.moments import MOMENT_PATTERN
from maxitor_plugin_sdk.roles import MemberRole
from pydantic import Field

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.context.ctx_constants import Ctx
from aoa.action_machine.domain import BaseCoreEntity
from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.entity import entity
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox

from ..diagram_domain import DiagramDomain
from ..fixture_controller import FIXTURE, DiagramRefusalError, FixtureController


@entity(description="An authorized example revision on the time scale", domain=DiagramDomain)
class DiagramMilestoneCoreEntity(BaseCoreEntity):
    id: str
    at: str
    title: str
    ref: str
    kind: Literal["snapshot"] = "snapshot"


class ListDiagramMilestonesParams(BaseParams):
    from_at: str = Field(pattern=MOMENT_PATTERN)
    to_at: str = Field(pattern=MOMENT_PATTERN)


class ListDiagramMilestonesResult(BaseResult):
    milestones: list[DiagramMilestoneCoreEntity]


@meta(description="List visible graph revisions in the requested range", domain=DiagramDomain)
@check_roles(MemberRole)
@connection(FixtureController, key=FIXTURE, description="Private diagram snapshots")
class ListDiagramMilestonesAction(BaseAction[ListDiagramMilestonesParams, ListDiagramMilestonesResult]):
    @regular_aspect("Validate the time range before accessing the fixture")
    async def range_aspect(
        self, params: ListDiagramMilestonesParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        try:
            for value in (params.from_at, params.to_at):
                datetime.strptime(value, "%Y-%m-%dT%H:%M:%S.%fZ")
        except ValueError as error:
            raise DiagramRefusalError(422) from error
        if params.to_at < params.from_at:
            raise DiagramRefusalError(422)
        return {}

    @summary_aspect("List the member's permitted milestones in time order")
    @context_requires(Ctx.User.user_id)
    async def milestones_summary(
        self, params: ListDiagramMilestonesParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> ListDiagramMilestonesResult:
        store = cast(FixtureController, connections[FIXTURE])
        user = str(ctx.get(Ctx.User.user_id))
        return ListDiagramMilestonesResult(milestones=[
            DiagramMilestoneCoreEntity(id=key, at=at, ref=key, title=f"Revision {key}")
            for key, at in store.points.items() if params.from_at <= at <= params.to_at and store.allowed(user, key)
        ])
