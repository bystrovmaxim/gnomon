"""Check the current reader or editor under the consumer's local transaction."""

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
from maxitor_plugin_sdk.references.reference_object import ReferenceObject
from maxitor_plugin_sdk.references.reference_refusal_error import ReferenceRefusalError
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain
from maxitor_plugin_sdk.references.storage.reference_consumer_storage import CONSUMER
from maxitor_plugin_sdk.references.storage.reference_consumer_storage_wrapper import ReferenceConsumerStorageWrapper
from maxitor_plugin_sdk.roles import MemberRole


class SourceAccessParams(BaseParams):
    organization_id: UUID = Field(description="Verified local organization")
    source: ReferenceObject = Field(description="Exact business lifetime to authorize")
    purpose: Literal["read", "edit"] = Field(description="Access required by this operation")


class SourceAccessResult(BaseResult):
    allowed: bool = Field(description="The member currently has the requested permission")
    title: str | None = Field(default=None, min_length=1, max_length=256, description="Display title for a readable blocker")


@meta(description="Ask the consumer for current rights to this exact source", domain=ReferencesDomain)
@check_roles(MemberRole)
@connection(ReferenceConsumerStorageWrapper, key=CONSUMER, description="Local source transaction")
@connection(ReferenceBindingsController, key=BINDINGS, description="Registered source types")
class SourceAccessAction(BaseAction[SourceAccessParams, SourceAccessResult]):
    @summary_aspect("Apply the consumer's domain policy to the verified member")
    async def source_summary(self, params: SourceAccessParams, state: BaseState, box: ToolsBox, connections: Connections) -> SourceAccessResult:
        registered = cast(ReferenceBindingsController, connections[BINDINGS]).sources.get(params.source.type)
        if registered is None:
            raise ReferenceRefusalError("not_found", 404)
        result = await box.run(registered, params, {CONSUMER: connections[CONSUMER]})
        if not isinstance(result, SourceAccessResult) or not result.allowed:
            raise ReferenceRefusalError("not_found", 404)
        return result
