# packages/maxitor/maxitor-core/maxitor/core/extensions/report_extension_refusal_action.py
"""Report a host refusal through the core's ordinary event machinery."""

from maxitor.core.extensions.core_extension_role import CoreExtensionRole
from maxitor.core.extensions.extension_access_domain import ExtensionAccessDomain
from maxitor.core.extensions.extension_refused_event import ExtensionRefusedEvent
from maxitor.core.extensions.private_action import private_action
from pydantic import Field

from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.emits import emits
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.logging import Channel
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class RefusalParams(BaseParams):
    """Only the operation and its reason, without caller input, settings or credentials."""

    stage: str = Field(description="Binding or dispatch")
    extension_id: str = Field(description="The affected extension")
    socket: str = Field(description="The affected socket, empty for a whole binding")
    reason: str = Field(description="The refusal code")


class RefusalResult(BaseResult):
    """The refusal has been reported."""


@private_action
@meta(description="Record why the host refused a core extension call", domain=ExtensionAccessDomain)
@check_roles(CoreExtensionRole)
class ReportExtensionRefusalAction(BaseAction[RefusalParams, RefusalResult]):
    """Only the host can write this event."""

    @summary_aspect("Record the stage, extension, socket and refusal code")
    @emits(ExtensionRefusedEvent)
    async def report_summary(self, params: RefusalParams, state: BaseState, box: ToolsBox, connections: Connections) -> RefusalResult:
        """Emit the typed event without recording caller values."""
        _ = (state, connections)
        await box.warning(
            Channel.security,
            "Extension {%var.extension_id} refused at {%var.stage} on {%var.socket} ({%var.reason})",
            ExtensionRefusedEvent(**params.model_dump()),
        )
        return RefusalResult()
