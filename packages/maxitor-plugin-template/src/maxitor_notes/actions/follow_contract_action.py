"""Advertise the live write and editor contract implemented by this plugin version."""

from maxitor_plugin_sdk.roles import MemberRole

from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox
from maxitor_notes.notes_domain import NotesDomain


class FollowContractParams(BaseParams):
    organization: str


class FollowContractResult(BaseResult):
    version: int = 1


@meta(description="Report support for tab-bound writes and the editor handshake", domain=NotesDomain)
@check_roles(MemberRole)
class FollowContractAction(BaseAction[FollowContractParams, FollowContractResult]):
    @summary_aspect("Report the installed protocol version")
    async def contract_summary(
        self, params: FollowContractParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> FollowContractResult:
        return FollowContractResult()
