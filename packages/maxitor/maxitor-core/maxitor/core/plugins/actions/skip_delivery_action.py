"""Only the administrator looking at this failing position may stop further attempts."""

from typing import cast
from uuid import UUID

from maxitor.core.errors import ConflictError, NotAllowedError
from maxitor.core.extensions.event_intake import INTAKE, EventIntakeController
from maxitor.core.plugins.actions.administrator import administrator_verdict, plugins
from maxitor.core.plugins.actions.admit_requirements import lifecycle
from maxitor.core.plugins.actions.check_delivery_access_action import CheckDeliveryAccessAction, DeliveryAccessParams
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.storage.plugins_storage import PLUGINS_CONNECTION_KEY, PluginsStorage
from maxitor.core.roles import AccountRole
from pydantic import UUID7, Field

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.context.ctx_constants import Ctx
from aoa.action_machine.intents.access_control import Verdict
from aoa.action_machine.intents.access_decide import access_decide
from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class SkipDeliveryParams(BaseParams):
    code: str = Field(min_length=1, max_length=200, description="Addressed organization")
    subscriber: str = Field(min_length=1, max_length=200, description="Displayed subscriber")
    event_id: UUID7 = Field(description="Displayed event identity")
    position: int = Field(strict=True, ge=1, le=2**63 - 1, description="Displayed position")


class SkipDeliveryResult(BaseResult):
    stopped: bool = Field(description="Further retries have stopped")
    fact_id: UUID = Field(description="Single permanent decision identity")


@meta(description="Stop further attempts at one displayed failed position", domain=PluginsDomain)
@check_roles(AccountRole)
@connection(PluginsStorage, key=PLUGINS_CONNECTION_KEY, description="Current organization and verified releases")
@connection(EventIntakeController, key=INTAKE, description="Selected events extension")
@depends(CheckDeliveryAccessAction, mode=UseCase.extend, description="Check the original position under the write lock")
class SkipDeliveryAction(BaseAction[SkipDeliveryParams, SkipDeliveryResult]):
    @access_decide("Require an administrator of the addressed organization")
    @context_requires(Ctx.User.user_id)
    async def administrator_access_decide(self, params: SkipDeliveryParams, box: ToolsBox, connections: Connections, ctx: ContextView) -> Verdict:
        _ = box
        return await administrator_verdict(connections, params.code, str(ctx.get(Ctx.User.user_id)))

    @summary_aspect("Verify authority under the lifecycle guard and resolve the same failed head")
    @context_requires(Ctx.User.user_id, Ctx.User.session_id, "user.review_tab")
    async def skip_summary(self, params: SkipDeliveryParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView) -> SkipDeliveryResult:
        _ = state
        if not ctx.get(Ctx.User.session_id) or not ctx.get("user.review_tab"):
            raise NotAllowedError("tab_binding_required")
        actor = str(ctx.get(Ctx.User.user_id))
        intake = cast(EventIntakeController, connections[INTAKE])
        store = plugins(connections)
        async with lifecycle(connections, params.code, actor) as (org, _when):
            organization = UUID(org["id"])
            status = await intake.status(organization)
            item = next(
                (row for row in status.queues
                 if row.organization == organization and row.subscriber == params.subscriber
                 and row.position == params.position and row.event_id == params.event_id),
                None,
            )
            period = None
            if item is not None:
                if not item.can_skip or item.attempts < 1 or item.head is None:
                    raise ConflictError("stale_delivery")
                access = await box.run(
                    CheckDeliveryAccessAction, DeliveryAccessParams(target=item.head, skip=True),
                    {PLUGINS_CONNECTION_KEY: store},
                )
                if access.status != "ready":
                    raise ConflictError("stale_delivery")
                period = item.head.optional_period_id
            outcome = await intake.skip_failed(
                store,
                organization=organization,
                subscriber=params.subscriber,
                actor=UUID(org["user_id"]),
                event_id=params.event_id,
                position=params.position,
                expected_period=period,
                repeat_only=item is None,
            )
            if not outcome.skipped or not outcome.fact_id:
                raise ConflictError("stale_delivery")
        return SkipDeliveryResult(stopped=True, fact_id=outcome.fact_id)
