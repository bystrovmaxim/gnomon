"""Declare the role and access check on a concrete receiver action."""

from typing import Any, cast

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.intents.access_control import FORBIDDEN_OBJECT, Allowed, Verdict
from aoa.action_machine.intents.access_decide import access_decide
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.model import BaseParams
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox
from maxitor_plugin_sdk.events.events_role import EventsRole


def event_receiver[T: type](action: T) -> T:
    """Attach both guards directly. The AOA resolver ignores inherited access decisions."""

    @access_decide("Require a delivery identity for the organization in the verified route")
    @context_requires("user.user_id", "user.organization_id", "user.organization", "user.receiver")
    async def delivery_access_decide(
        self: object, params: BaseParams, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> Verdict:
        _ = params, box, connections
        if (
            ctx.get("user.user_id") == "core:events"
            and ctx.get("user.organization_id")
            and ctx.get("user.organization")
            and ctx.get("user.receiver")
        ):
            return Allowed()
        return FORBIDDEN_OBJECT

    cast(Any, action).delivery_access_decide = delivery_access_decide
    check_roles(EventsRole)(action)
    return action
