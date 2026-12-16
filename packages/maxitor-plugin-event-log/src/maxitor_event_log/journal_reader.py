"""Apply the same read policy to the list, bars, points and cards."""

from typing import Any, cast

from maxitor_plugin_sdk.roles import AdministratorRole

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.intents.access_control import FORBIDDEN_OBJECT, Allowed, Verdict
from aoa.action_machine.intents.access_decide import access_decide
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.model import BaseParams
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


def journal_reader[T: type](action: T) -> T:
    """Attach the guard to the concrete AOA action."""

    @access_decide("Require the fresh administrator grant for this request")
    @context_requires("user.organization_id", "user.grant")
    async def journal_access_decide(
        self: object, params: BaseParams, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> Verdict:
        _ = params, box, connections
        if ctx.get("user.organization_id") and ctx.get("user.grant"):
            return Allowed()
        return FORBIDDEN_OBJECT

    cast(Any, action).journal_access_decide = journal_access_decide
    check_roles(AdministratorRole)(action)
    return action
