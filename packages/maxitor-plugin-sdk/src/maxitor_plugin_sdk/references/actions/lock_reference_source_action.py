"""Acquire consumer locks in the same order for edits, including a whole-source removal."""

from typing import Any, Literal, cast
from uuid import UUID

from pydantic import Field

from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox
from maxitor_plugin_sdk.check_installation_write_action import (
    CheckInstallationWriteAction,
    CheckInstallationWriteParams,
)
from maxitor_plugin_sdk.installation_write_storage import WRITE
from maxitor_plugin_sdk.references.actions.source_access_action import SourceAccessAction, SourceAccessParams
from maxitor_plugin_sdk.references.model.reference_slot_core_entity import ReferenceSlotCoreEntity
from maxitor_plugin_sdk.references.reference_bindings_controller import BINDINGS, ReferenceBindingsController
from maxitor_plugin_sdk.references.reference_object import Identifier, ReferenceObject
from maxitor_plugin_sdk.references.reference_refusal_error import ReferenceRefusalError
from maxitor_plugin_sdk.references.reference_slot import ReferenceSlot
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain
from maxitor_plugin_sdk.references.storage.reference_consumer_storage import CONSUMER
from maxitor_plugin_sdk.references.storage.reference_consumer_storage_wrapper import ReferenceConsumerStorageWrapper
from maxitor_plugin_sdk.roles import MemberRole


class LockReferenceSourceParams(BaseParams):
    organization_id: UUID = Field(description="Current organization")
    consumer_organization_plugin_id: UUID = Field(description="Local installation")
    source: ReferenceObject = Field(description="Exact source lifetime")
    purpose: Literal["read", "edit"] = Field(description="Current right to check")
    slot: ReferenceSlot | None = Field(default=None, description="Single selected slot or all on removal")
    relation: Identifier | None = Field(default=None, description="Use bound to the selected slot")


class LockReferenceSourceResult(BaseResult):
    slots: tuple[ReferenceSlot, ...] = Field(description="Locked slots with their actual local versions")
    relations: tuple[str, ...] = Field(description="Use corresponding to each slot in lock order")
    title: str | None = Field(description="Display title if the member may read it")


@meta(description="Lock a source before any of its slots or operations", domain=ReferencesDomain)
@check_roles(MemberRole)
@connection(ReferenceConsumerStorageWrapper, key=CONSUMER, description="Local source transaction")
@connection(ReferenceBindingsController, key=BINDINGS, description="Declared sources")
@depends(SourceAccessAction, mode=UseCase.include, description="Check current object access")
@depends(CheckInstallationWriteAction, mode=UseCase.extend, description="Verify the signed installation under the organization lock")
class LockReferenceSourceAction(BaseAction[LockReferenceSourceParams, LockReferenceSourceResult]):
    @result_instance("rows", tuple, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Enter local admission and require the observed lifetime before enumerating slots")
    async def source_aspect(self, params: LockReferenceSourceParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        store = cast(ReferenceConsumerStorageWrapper, connections[CONSUMER])
        org, consumer = params.organization_id, params.consumer_organization_plugin_id
        admission = await store.reference_admission(org, consumer)
        if not admission or admission.state.current_state != "open":
            raise ReferenceRefusalError("reference_unavailable", 409)
        if params.purpose == "edit":
            await box.run(CheckInstallationWriteAction, CheckInstallationWriteParams(
                organization_id=org, installation_id=consumer,
            ), {WRITE: store})
        source = await store.reference_source(org, consumer, params.source.lifetime, lock=True)
        if not source or source.closed_at or (source.source_type, source.source_key) != (params.source.type, params.source.key):
            raise ReferenceRefusalError("not_found", 404)
        rows = await store.reference_slots(org, source.id, params.slot.id if params.slot else None, lock=True)
        if params.slot and (not rows or rows[0].relation != params.relation or rows[0].slot_key != params.slot.key):
            raise ReferenceRefusalError("not_found", 404)
        return {"rows": rows}

    @summary_aspect("Recheck domain rights in the request's verified member context")
    async def source_summary(self, params: LockReferenceSourceParams, state: BaseState, box: ToolsBox, connections: Connections) -> LockReferenceSourceResult:
        access = await box.run(SourceAccessAction, SourceAccessParams(
            organization_id=params.organization_id, source=params.source, purpose=params.purpose,
        ), connections)
        rows = cast(tuple[ReferenceSlotCoreEntity, ...], state["rows"])
        return LockReferenceSourceResult(
            slots=tuple(ReferenceSlot(id=row.id, key=row.slot_key, version=row.slot_version) for row in rows),
            relations=tuple(row.relation for row in rows), title=access.title,
        )
