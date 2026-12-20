"""Advertise the editor handshake and tab-bound writes of the private card panels."""

from maxitor_plugin_sdk.roles import MemberRole
from pydantic import Field

from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox

from .card_domain import CardDomain


class FollowContractParams(BaseParams):
    organization: str = Field(description="Organization checked against the member token")


class FollowContractResult(BaseResult):
    version: int = Field(default=1, description="Supported Follow protocol version")


@meta(description="Report the card editor's Follow protocol", domain=CardDomain)
@check_roles(MemberRole)
class FollowContractAction(BaseAction[FollowContractParams, FollowContractResult]):
    @summary_aspect("Return the version supported by this installation")
    async def contract_summary(
        self, params: FollowContractParams, state: BaseState, box: ToolsBox, connections: Connections,
    ) -> FollowContractResult:
        return FollowContractResult()
