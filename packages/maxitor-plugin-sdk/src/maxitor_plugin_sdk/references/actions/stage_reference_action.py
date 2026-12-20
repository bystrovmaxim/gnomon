"""Prepare an immutable proposal or switch one slot under the original request and member."""

from datetime import UTC, datetime, timedelta
from typing import Any, Literal, cast
from uuid import UUID, uuid4

from pydantic import Field

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.domain import AssociationOne
from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox
from maxitor_plugin_sdk.references.actions.lock_reference_source_action import (
    LockReferenceSourceAction,
    LockReferenceSourceParams,
)
from maxitor_plugin_sdk.references.actions.write_reference_source_action import (
    WriteReferenceSourceAction,
    WriteReferenceSourceParams,
)
from maxitor_plugin_sdk.references.model.reference_action_enum_entity import ReferenceActionEnumEntity
from maxitor_plugin_sdk.references.model.reference_operation_core_entity import (
    ReferenceOperationCoreEntity,
    ReferenceOperationLifecycle,
)
from maxitor_plugin_sdk.references.reference_bindings_controller import BINDINGS, ReferenceBindingsController
from maxitor_plugin_sdk.references.reference_change import ReferenceChange
from maxitor_plugin_sdk.references.reference_provider import ReferenceProvider
from maxitor_plugin_sdk.references.reference_refusal_error import ReferenceRefusalError
from maxitor_plugin_sdk.references.reference_selection import ReferenceSelection
from maxitor_plugin_sdk.references.reference_use import ReferenceUse
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain
from maxitor_plugin_sdk.references.storage.reference_consumer_storage import CONSUMER
from maxitor_plugin_sdk.references.storage.reference_consumer_storage_wrapper import ReferenceConsumerStorageWrapper
from maxitor_plugin_sdk.roles import MemberRole


class StageReferenceParams(BaseParams):
    edit: ReferenceSelection = Field(description="Member choice with original request identity")
    provider: ReferenceProvider = Field(description="Installation pair verified on this request")
    action: Literal["attach", "replace"] = Field(description="Create a link or replace an existing one")
    reserved: UUID | None = Field(default=None, description="Generation reserved at the owner, absent on prepare")


class StageReferenceResult(BaseResult):
    change: ReferenceChange = Field(description="Recorded decision or existing proposal")


@meta(description="Prepare or locally commit one member's reserved generation", domain=ReferencesDomain)
@check_roles(MemberRole)
@connection(ReferenceConsumerStorageWrapper, key=CONSUMER, description="Ongoing local transaction")
@connection(ReferenceBindingsController, key=BINDINGS, description="Registered domain bindings")
@depends(LockReferenceSourceAction, mode=UseCase.include, description="Lock and recheck member edit access")
@depends(WriteReferenceSourceAction, mode=UseCase.extend, description="Make the source edit part of the final switch")
class StageReferenceAction(BaseAction[StageReferenceParams, StageReferenceResult]):
    @result_instance("actor", UUID, required=True)  # type: ignore[untyped-decorator]
    @result_instance("version", int, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Require the exact declaration and installation before reading the member's source")
    @context_requires("user.user_id")
    async def source_aspect(self, params: StageReferenceParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView) -> dict[str, Any]:
        edit, provider = params.edit, params.provider
        bindings = cast(ReferenceBindingsController, connections[BINDINGS])
        if not provider.owner_organization_plugin_id or ReferenceUse(
            owner=edit.owner, source=edit.source.type, relation=edit.relation, target=edit.target.type,
        ) not in bindings.uses:
            raise ReferenceRefusalError("not_found", 404)
        source = await box.run(LockReferenceSourceAction, LockReferenceSourceParams(
            organization_id=provider.organization_id, consumer_organization_plugin_id=provider.consumer_organization_plugin_id,
            source=edit.source, slot=edit.slot, relation=edit.relation, purpose="edit",
        ), connections)
        return {"actor": UUID(str(ctx.get("user.user_id"))), "version": source.slots[0].version}

    @result_instance("generation", UUID, required=True)  # type: ignore[untyped-decorator]
    @result_instance("outcome", str, required=True)  # type: ignore[untyped-decorator]
    @result_instance("previous", tuple, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Reuse only an identical intent and compare the recorded version before any switch")
    @context_requires("user.organization")
    async def intent_aspect(self, params: StageReferenceParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView) -> dict[str, Any]:
        store = cast(ReferenceConsumerStorageWrapper, connections[CONSUMER])
        edit, org = params.edit, params.provider.organization_id
        fingerprint = edit.fingerprint(params.action)
        attempts = await store.reference_operations(org, edit.operation_id, lock=True)
        current = await store.reference_attachment(org, edit.slot.id)
        prior = (current.id,) if current else ()
        if attempts:
            operation = attempts[0]
            generation = cast(UUID, operation.subject_reference_attachment.id)
            attachment = await store.reference_attachment(org, edit.slot.id, generation)
            if operation.request_fingerprint != fingerprint or operation.actor_id != state["actor"]:
                raise ReferenceRefusalError("reference_operation_conflict", 409)
            if (
                not attachment or attachment.owner_organization_plugin_id != params.provider.owner_organization_plugin_id
                or (params.reserved is not None and params.reserved != generation)
            ):
                raise ReferenceRefusalError("reference_operation_conflict", 409)
            previous = (operation.previous_reference_attachment.id,) if operation.previous_reference_attachment else ()
            if operation.state.current_state != "prepared":
                return {"generation": generation, "outcome": operation.state.current_state, "previous": previous}
            if previous != prior or state["version"] != edit.slot.version:
                raise ReferenceRefusalError("reference_slot_conflict", 409)
            return {"generation": generation, "outcome": "prepared", "previous": previous}
        if params.reserved is not None:
            raise ReferenceRefusalError("evidence_missing", 409)
        if state["version"] != edit.slot.version or (params.action == "replace") != bool(current):
            raise ReferenceRefusalError("reference_slot_conflict", 409)
        generation = uuid4()
        await store.propose_reference_attachment(
            org, edit.slot.id, generation, cast(UUID, params.provider.owner_organization_plugin_id), edit.owner, edit.target,
        )
        action = ReferenceActionEnumEntity.by_code(params.action)
        await store.add_reference_operation(ReferenceOperationCoreEntity.partial(
            id=edit.operation_id, organization_id=org, organization_code=str(ctx.get("user.organization")),
            reference_slot=AssociationOne(id=edit.slot.id), subject_reference_attachment=AssociationOne(id=generation),
            previous_reference_attachment=AssociationOne(id=current.id) if current else None,
            reference_action=AssociationOne(id=action.code, entity=action), expected_slot_version=edit.slot.version,
            request_fingerprint=fingerprint, state=ReferenceOperationLifecycle("prepared"), actor_id=state["actor"],
            resulting_slot_version=None, next_retry_at=datetime.now(UTC) + timedelta(seconds=30),
        ))
        await store.add_reference_step(org, edit.operation_id, generation, "reserve")
        return {"generation": generation, "outcome": "prepared", "previous": prior}

    @summary_aspect("Publish only a reserved generation and retain every preceding release in the same commit")
    async def stage_summary(self, params: StageReferenceParams, state: BaseState, box: ToolsBox, connections: Connections) -> StageReferenceResult:
        store = cast(ReferenceConsumerStorageWrapper, connections[CONSUMER])
        edit, org = params.edit, params.provider.organization_id
        generation = cast(UUID, state["generation"])
        saved = state["outcome"] == "saved"
        if params.reserved and state["outcome"] == "prepared":
            await box.run(WriteReferenceSourceAction, WriteReferenceSourceParams(
                organization_id=org, operation_id=edit.operation_id, action=params.action, source=edit.source,
                relation=edit.relation, slot=edit.slot, generation=generation, target=edit.target,
            ), connections)
            for previous in cast(tuple[UUID, ...], state["previous"]):
                await store.change_reference_attachment(org, edit.slot.id, previous, "current", "removed")
                await store.add_reference_step(org, edit.operation_id, previous, "release")
            await store.change_reference_attachment(org, edit.slot.id, generation, "proposed", "current")
            await store.advance_reference_slot(org, edit.slot.id, edit.slot.version)
            await store.finish_reference_operation(org, edit.operation_id, "saved", edit.slot.version + 1)
            await store.add_reference_step(org, edit.operation_id, generation, "confirm")
            saved = True
        return StageReferenceResult(change=ReferenceChange(
            operation_id=edit.operation_id, generation=generation,
            outcome="saved" if saved else "cancelled" if state["outcome"] == "cancelled" else "pending",
            slot_version=edit.slot.version + 1 if saved else None,
        ))
