"""The approval host includes a second private action under the same internal gate."""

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

from .private_sdk_read import PrivateSdkReadAction, SdkResult


class DispatchSdkParams(BaseParams):
    """Only a bound connection can select this operation."""


@private_action
@meta(description="Dispatch the private SDK read", domain=PlatformDomain)
@check_roles(CoreExtensionRole)
@depends(PrivateSdkReadAction, mode=UseCase.include, description="Read the SDK major")
class DispatchSdkAction(BaseAction[DispatchSdkParams, SdkResult]):
    @summary_aspect("Call the fixed private SDK action")
    async def dispatch_summary(self, params: DispatchSdkParams, state: BaseState, box: ToolsBox, connections: Connections) -> SdkResult:
        return await run_private(self, box)
