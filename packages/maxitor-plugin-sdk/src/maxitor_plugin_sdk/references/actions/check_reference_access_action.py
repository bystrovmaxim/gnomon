"""Verify one registered target under the current reader or initiating member."""

from typing import Literal, cast
from uuid import UUID

from pydantic import Field

from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox
from maxitor_plugin_sdk.references.reference_bindings_controller import BINDINGS, ReferenceBindingsController
from maxitor_plugin_sdk.references.reference_object import Identifier, ObjectKey
from maxitor_plugin_sdk.references.reference_panel import ReferencePanel
from maxitor_plugin_sdk.references.reference_refusal_error import ReferenceRefusalError
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain
from maxitor_plugin_sdk.references.storage.reference_owner_storage import OWNER
from maxitor_plugin_sdk.references.storage.reference_owner_storage_wrapper import ReferenceOwnerStorageWrapper
from maxitor_plugin_sdk.roles import MemberRole


class ReferenceAccessParams(BaseParams):
    organization_id: UUID = Field(description="Verified organization of the member")
    target_type: Identifier = Field(description="Registered target type")
    target_key: ObjectKey = Field(description="Object whose current access is required")
    purpose: Literal["use", "read", "open"] = Field(description="Required object capability")


class ReferenceAccessResult(BaseResult):
    allowed: bool = Field(description="The current actor has the requested object right")
    panel: ReferencePanel | None = Field(default=None, description="Destination returned only on opening")


@meta(description="Verify object rights with the plugin's registered action", domain=ReferencesDomain)
@check_roles(MemberRole)
@connection(ReferenceOwnerStorageWrapper, key=OWNER, description="Owner's ongoing transaction")
@connection(ReferenceBindingsController, key=BINDINGS, description="Declared target access actions")
class CheckReferenceAccessAction(BaseAction[ReferenceAccessParams, ReferenceAccessResult]):
    @summary_aspect("Use the registered domain action without opening a second transaction")
    async def access_summary(self, params: ReferenceAccessParams, state: BaseState, box: ToolsBox, connections: Connections) -> ReferenceAccessResult:
        bindings = cast(ReferenceBindingsController, connections[BINDINGS])
        action = bindings.targets.get(params.target_type)
        if action is None:
            raise ReferenceRefusalError("not_found", 404)
        result = await box.run(action, params, {OWNER: connections[OWNER]})
        if not isinstance(result, ReferenceAccessResult) or not result.allowed:
            raise ReferenceRefusalError("not_found", 404)
        return result
