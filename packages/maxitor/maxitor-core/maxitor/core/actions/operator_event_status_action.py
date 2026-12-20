"""Read-only diagnostics require an explicitly configured installation account."""

from typing import cast

from maxitor.core.extension_api.queue_status_schema import QueueStatusSchema
from maxitor.core.extension_api.refusal_status_schema import RefusalStatusSchema
from maxitor.core.extension_api.writer_status_schema import WriterStatusSchema
from maxitor.core.extensions.event_intake import INTAKE, EventIntakeController, IntakeUnavailableError
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.roles import AccountRole
from pydantic import Field

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.context.ctx_constants import Ctx
from aoa.action_machine.intents.access_control import FORBIDDEN_OBJECT, Allowed, Verdict
from aoa.action_machine.intents.access_decide import access_decide
from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class OperatorStatusParams(BaseParams):
    """This read has no client-controlled scope."""


class OperatorStatusResult(BaseResult):
    available: bool = Field(description="The selected extension responded")
    queues: list[QueueStatusSchema] = Field(default_factory=list, description="Installation queue counters")
    refusals: list[RefusalStatusSchema] = Field(
        default_factory=list, description="Recent final refusals without content"
    )
    writers: list[WriterStatusSchema] = Field(default_factory=list, description="Installation writer counters")
    thresholds: dict[str, int] = Field(default_factory=dict, description="Inclusive warning thresholds")


@meta(description="Read installation-wide delivery diagnostics", domain=PluginsDomain)
@check_roles(AccountRole)
@connection(EventIntakeController, key=INTAKE, description="Installation operator configuration and private signals")
class OperatorEventStatusAction(BaseAction[OperatorStatusParams, OperatorStatusResult]):
    @access_decide("Require an explicitly configured operator account")
    @context_requires(Ctx.User.user_id)
    async def operator_access_decide(self, params: OperatorStatusParams, box: ToolsBox, connections: Connections, ctx: ContextView) -> Verdict:
        _ = params, box
        accounts = cast(EventIntakeController, connections[INTAKE]).operators
        return Allowed() if str(ctx.get(Ctx.User.user_id)) in accounts else FORBIDDEN_OBJECT

    @summary_aspect("Return only transport diagnostics")
    async def inspect_summary(self, params: OperatorStatusParams, state: BaseState, box: ToolsBox, connections: Connections) -> OperatorStatusResult:
        _ = params, state, box
        intake = cast(EventIntakeController, connections[INTAKE])
        try:
            data = await intake.status(None)
        except IntakeUnavailableError:
            return OperatorStatusResult(available=False)
        return OperatorStatusResult(
            available=True,
            queues=[item.model_copy(update={"head": None, "can_skip": False}) for item in data.queues],
            writers=data.writers,
            refusals=data.refusals,
            thresholds=data.thresholds,
        )
