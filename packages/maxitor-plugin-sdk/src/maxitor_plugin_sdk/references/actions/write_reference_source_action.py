"""Delegate exactly one domain change inside the local consumer transaction."""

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
from maxitor_plugin_sdk.references.reference_object import Identifier, ReferenceObject
from maxitor_plugin_sdk.references.reference_refusal_error import ReferenceRefusalError
from maxitor_plugin_sdk.references.reference_slot import ReferenceSlot
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain
from maxitor_plugin_sdk.references.storage.reference_consumer_storage import CONSUMER
from maxitor_plugin_sdk.references.storage.reference_consumer_storage_wrapper import ReferenceConsumerStorageWrapper
from maxitor_plugin_sdk.roles import MemberRole


class WriteReferenceSourceParams(BaseParams):
    organization_id: UUID = Field(description="Verified local organization")
    operation_id: UUID = Field(description="Original member operation")
    source: ReferenceObject = Field(description="Exact local source")
    action: Literal["attach", "replace", "detach", "remove"] = Field(description="Requested change")
    relation: Identifier | None = Field(default=None, description="Declared use or absent for source deletion")
    slot: ReferenceSlot | None = Field(default=None, description="Edited slot or absent for source deletion")
    generation: UUID | None = Field(default=None, description="Saved or removed generation")
    target: ReferenceObject | None = Field(default=None, description="New target on attach or replace")


class WriteReferenceSourceResult(BaseResult):
    accepted: bool = Field(description="The plugin accepted its part of the transaction")


@meta(description="Write the business change without a second transaction", domain=ReferencesDomain)
@check_roles(MemberRole)
@connection(ReferenceConsumerStorageWrapper, key=CONSUMER, description="Ongoing consumer transaction")
@connection(ReferenceBindingsController, key=BINDINGS, description="Registered source writes")
class WriteReferenceSourceAction(BaseAction[WriteReferenceSourceParams, WriteReferenceSourceResult]):
    @summary_aspect("Refuse the entire transaction when the domain declines the edit")
    async def write_summary(self, params: WriteReferenceSourceParams, state: BaseState, box: ToolsBox, connections: Connections) -> WriteReferenceSourceResult:
        registered = cast(ReferenceBindingsController, connections[BINDINGS]).writes.get(params.source.type)
        if registered is None:
            raise ReferenceRefusalError("not_found", 404)
        result = await box.run(registered, params, {CONSUMER: connections[CONSUMER]})
        if not isinstance(result, WriteReferenceSourceResult) or not result.accepted:
            raise ReferenceRefusalError("reference_slot_conflict", 409)
        return result
