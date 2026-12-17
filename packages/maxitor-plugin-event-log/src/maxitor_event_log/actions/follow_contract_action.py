"""Advertise the read-only panel protocol."""

from maxitor_plugin_sdk.roles import AdministratorRole

from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox
from maxitor_event_log.event_log_domain import EventLogDomain


class FollowContractParams(BaseParams):
    organization: str


class FollowContractResult(BaseResult):
    version: int = 1


@meta(description="Report support for the read-only panel protocol", domain=EventLogDomain)
@check_roles(AdministratorRole)
class FollowContractAction(BaseAction[FollowContractParams, FollowContractResult]):
    @summary_aspect("Report the installed protocol version")
    async def contract_summary(
        self, params: FollowContractParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> FollowContractResult:
        return FollowContractResult()
