"""An organization's queue health and capture gaps, isolated from the operator view."""

from typing import cast
from uuid import UUID

from maxitor.core.extension_api.queue_status_schema import QueueStatusSchema
from maxitor.core.extensions.event_intake import INTAKE, EventIntakeController, IntakeUnavailableError
from maxitor.core.plugins.actions.administrator import administered, administrator_verdict, plugins
from maxitor.core.plugins.event_preview import source_coverage
from maxitor.core.plugins.event_source_schema import EventSourceSchema
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.storage.plugins_storage import PLUGINS_CONNECTION_KEY, PluginsStorage
from maxitor.core.roles import AccountRole
from pydantic import Field

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.context.ctx_constants import Ctx
from aoa.action_machine.intents.access_control import Verdict
from aoa.action_machine.intents.access_decide import access_decide
from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class StatusParams(BaseParams):
    code: str = Field(min_length=1, max_length=200, description="Addressed organization")


class StatusResult(BaseResult):
    available: bool = Field(description="The selected extension responded")
    queues: list[QueueStatusSchema] = Field(default_factory=list, description="Outstanding queue heads")
    sources: list[EventSourceSchema] = Field(default_factory=list, description="Organization capture coverage")
    journal: bool = Field(default=False, description="Active organization grant")
    thresholds: dict[str, int] = Field(default_factory=dict, description="Queue thresholds")


@meta(description="Inspect the addressed organization's delivery", domain=PluginsDomain)
@check_roles(AccountRole)
@connection(PluginsStorage, key=PLUGINS_CONNECTION_KEY, description="Current organization and verified releases")
@connection(EventIntakeController, key=INTAKE, description="Selected events extension")
class EventStatusAction(BaseAction[StatusParams, StatusResult]):
    @access_decide("Require an administrator of the addressed organization")
    @context_requires(Ctx.User.user_id)
    async def administrator_access_decide(
        self, params: StatusParams, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> Verdict:
        _ = box
        return await administrator_verdict(connections, params.code, str(ctx.get(Ctx.User.user_id)))

    @summary_aspect("Recheck the organization and project only local queue signals")
    @context_requires(Ctx.User.user_id)
    async def status_summary(
        self, params: StatusParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> StatusResult:
        _ = state, box
        intake = cast(EventIntakeController, connections[INTAKE])
        org = await administered(connections, params.code, str(ctx.get(Ctx.User.user_id)))
        if not intake.delivery_active:
            return StatusResult(available=False)
        store = plugins(connections)
        try:
            status = await intake.status(UUID(org["id"]))
        except IntakeUnavailableError:
            return StatusResult(available=False)
        return StatusResult(
            available=True,
            queues=[item for item in status.queues if item.organization == UUID(org["id"])],
            sources=await source_coverage(store, org["id"]),
            journal=bool(await store.journal_access(org["id"])),
            thresholds={key: value for key, value in status.thresholds.items() if key in ("attempts", "depth", "age")},
        )
