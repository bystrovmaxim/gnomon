# packages/maxitor/maxitor-core/tests/extension_host/private_read_action.py
"""The stand's private read is never shipped in the ordinary core package."""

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


class ReadParams(BaseParams):
    """The caller provides no arguments."""


class VersionResult(BaseResult):
    """Only the version of the running core, without the rest of its passport."""

    version: str = Field(strict=True, min_length=1, description="The release of the running core")


@private_action
@meta(description="Read the running core version for the test extension", domain=PlatformDomain)
@check_roles(CoreExtensionRole)
class PrivateReadAction(BaseAction[ReadParams, VersionResult]):
    """This gate runs even when called directly outside the socket dispatcher."""

    @summary_aspect("Return only the running version")
    async def read_summary(self, params: ReadParams, state: BaseState, box: ToolsBox, connections: Connections) -> VersionResult:
        """The executing core is authoritative."""
        _ = (params, state, box, connections)
        return VersionResult(version=core_passport()["version"])
