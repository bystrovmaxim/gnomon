# packages/maxitor/maxitor-core/maxitor/core/plugins/actions/retry_install_action.py
"""
RetryInstallAction — an administrator retries a failed install; the installer takes it up again.

::

    POST /api/v1/plugins/retry  {code, passport_id} {state: "installing"} | 409 not_failed
"""

from __future__ import annotations

from maxitor.core.plugins.actions.administrator import administrator_verdict, plugins
from maxitor.core.plugins.actions.admit_requirements import admit, lifecycle
from maxitor.core.plugins.actions.change_plugin_state import live_row, move
from maxitor.core.plugins.actions.request_install_action import PluginParams, PluginStateResult
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.storage.plugins_storage import PLUGINS_CONNECTION_KEY, PluginsStorage
from maxitor.core.roles import AccountRole

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.context.ctx_constants import Ctx
from aoa.action_machine.intents.access_control import Verdict
from aoa.action_machine.intents.access_decide import access_decide
from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


@meta(description="Retry a failed install of a plugin", domain=PluginsDomain)
@check_roles(AccountRole)
@connection(PluginsStorage, key=PLUGINS_CONNECTION_KEY, description="The schema plugins")
class RetryInstallAction(BaseAction[PluginParams, PluginStateResult]):
    """
    AI-CORE-BEGIN
    ROLE: Send a failed install back to the installer.
    CONTRACT: 404 for a plugin the organization does not run; 409 not_failed in another state.
    AI-CORE-END
    """

    @access_decide("Let through only an active administrator of the organization")
    @context_requires(Ctx.User.user_id)
    async def administrator_access_decide(
        self, params: PluginParams, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> Verdict:
        """The same refusal as for a made-up address."""
        _ = box
        return await administrator_verdict(connections, params.code, str(ctx.get(Ctx.User.user_id)))

    @summary_aspect("Move a failed install back to installing")
    @context_requires(Ctx.User.user_id)
    async def retry_summary(
        self, params: PluginParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> PluginStateResult:
        """The installer finds the row on its next round."""
        _ = state
        account_id = str(ctx.get(Ctx.User.user_id))
        async with lifecycle(connections, params.code, account_id) as (organization, changed):
            row = await live_row(connections, organization["id"], params.passport_id, "failed")
            await admit(plugins(connections),row)
            await move(connections, organization["id"], row["row_id"], "installing", account_id, type(self).__name__, changed)
        return PluginStateResult(state="installing")
