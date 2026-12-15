"""Second, independent zero-argument read compiled only into the approval host."""

from maxitor.core.actions.passport import core_passport
from maxitor.core.domains import PlatformDomain
from maxitor.core.extensions.core_extension_role import CoreExtensionRole
from maxitor.core.extensions.private_action import private_action
from pydantic import Field

from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class SdkParams(BaseParams):
    """The SDK major needs no parameters."""


class SdkResult(BaseResult):
    sdk: int = Field(strict=True, gt=0, description="SDK major of this build")


@private_action
@meta(description="Read the running SDK major on the approval stand", domain=PlatformDomain)
@check_roles(CoreExtensionRole)
class PrivateSdkReadAction(BaseAction[SdkParams, SdkResult]):
    @summary_aspect("Return only the SDK major")
    async def read_summary(self, params: SdkParams, state: BaseState, box: ToolsBox, connections: Connections) -> SdkResult:
        return SdkResult(sdk=core_passport()["sdk"])
