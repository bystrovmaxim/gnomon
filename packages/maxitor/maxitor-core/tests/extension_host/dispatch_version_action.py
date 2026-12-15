# packages/maxitor/maxitor-core/tests/extension_host/dispatch_version_action.py
"""Declare the single mandatory child on the test build's version operation."""

from maxitor.core.domains import PlatformDomain
from maxitor.core.extensions.core_extension_role import CoreExtensionRole
from maxitor.core.extensions.dispatch import run_private
from maxitor.core.extensions.private_action import private_action

from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox

from .private_read_action import PrivateReadAction, VersionResult


class DispatchParams(BaseParams):
    """No extension-supplied arguments or target."""


@private_action
@meta(description="Dispatch the private version read", domain=PlatformDomain)
@check_roles(CoreExtensionRole)
@depends(PrivateReadAction, mode=UseCase.include, description="Only the stand's fixed version read")
class DispatchVersionAction(BaseAction[DispatchParams, VersionResult]):
    """The host owns the dependency and both role checks."""

    @summary_aspect("Call the declared private action")
    async def dispatch_summary(self, params: DispatchParams, state: BaseState, box: ToolsBox, connections: Connections) -> VersionResult:
        """Always run the include through the AOA toolbox."""
        _ = (params, state, connections)
        return await run_private(self, box)
