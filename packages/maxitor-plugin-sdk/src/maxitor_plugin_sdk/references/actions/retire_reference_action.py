"""Record exact release obligations without contacting an owner."""

from datetime import UTC, datetime
from typing import Any, cast
from uuid import UUID, uuid5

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
from maxitor_plugin_sdk.references.actions.cancel_reference_attempt_action import (
    CancelReferenceAttemptAction,
    CancelReferenceAttemptParams,
)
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
from maxitor_plugin_sdk.references.reference_edit import ReferenceEdit
from maxitor_plugin_sdk.references.reference_object import ReferenceObject
from maxitor_plugin_sdk.references.reference_provider import ReferenceProvider
from maxitor_plugin_sdk.references.reference_refusal_error import ReferenceRefusalError
from maxitor_plugin_sdk.references.reference_slot import ReferenceSlot
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain
from maxitor_plugin_sdk.references.storage.reference_consumer_storage import CONSUMER
from maxitor_plugin_sdk.references.storage.reference_consumer_storage_wrapper import ReferenceConsumerStorageWrapper
from maxitor_plugin_sdk.roles import MemberRole


class RetireReferenceParams(BaseParams):
    provider: ReferenceProvider = Field(description="Verified local installation")
    operation_id: UUID = Field(description="Member's removal identity")
    source: ReferenceObject = Field(description="Exact local source")
    detach: ReferenceEdit | None = Field(description="One slot to detach or absent for source deletion")


class RetireReferenceResult(BaseResult):
    change: ReferenceChange = Field(description="Pending local removal awaiting commit")


@meta(description="Retire a use or every generation held by a deleted source", domain=ReferencesDomain)
@check_roles(MemberRole)
@connection(ReferenceConsumerStorageWrapper, key=CONSUMER, description="Existing consumer transaction")
@connection(ReferenceBindingsController, key=BINDINGS, description="Source edit and write actions")
@depends(LockReferenceSourceAction, mode=UseCase.include, description="Lock the source and its slots first")
@depends(WriteReferenceSourceAction, mode=UseCase.extend, description="Perform the business removal")
@depends(CancelReferenceAttemptAction, mode=UseCase.extend, description="Fence pending saves before closing a source")
class RetireReferenceAction(BaseAction[RetireReferenceParams, RetireReferenceResult]):
    @result_instance("slots", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("relations", tuple, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Lock the live source, compare the requested slot and authorize its removal")
    async def locks_aspect(self, params: RetireReferenceParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        edit, local = params.detach, params.provider
        actual = await box.run(LockReferenceSourceAction, LockReferenceSourceParams(
            organization_id=local.organization_id, consumer_organization_plugin_id=local.consumer_organization_plugin_id,
            source=params.source, purpose="edit", relation=edit.relation if edit else None, slot=edit.slot if edit else None,
        ), connections)
        return {"slots": actual.slots, "relations": actual.relations}

    @result_instance("removed", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("replay", bool, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Keep the old lifetime and owner for each release and stop competing edits to a deleted source")
    @context_requires("user.organization", "user.user_id")
    async def retire_aspect(self, params: RetireReferenceParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView) -> dict[str, Any]:
        store = cast(ReferenceConsumerStorageWrapper, connections[CONSUMER])
        org = params.provider.organization_id
        actor = UUID(str(ctx.get("user.user_id")))
        edit = params.detach
        removed: list[UUID] = []
        for slot, relation in zip(cast(tuple[ReferenceSlot, ...], state["slots"]), cast(tuple[str, ...], state["relations"]), strict=True):
            if edit:
                attempts = await store.reference_operations(org, params.operation_id, lock=True)
                if attempts:
                    attempt = attempts[0]
                    if attempt.actor_id != actor or attempt.request_fingerprint != edit.fingerprint("detach"):
                        raise ReferenceRefusalError("reference_operation_conflict", 409)
                    return {"removed": (attempt.subject_reference_attachment.id,), "replay": True}
                if slot != edit.slot:
                    raise ReferenceRefusalError("reference_slot_conflict", 409)
            else:
                for pending in await store.reference_operations(org, slot=slot.id, lock=True):
                    if pending.state.current_state == "prepared":
                        await box.run(CancelReferenceAttemptAction, CancelReferenceAttemptParams(
                            organization_id=org, consumer_organization_plugin_id=params.provider.consumer_organization_plugin_id,
                            operation_id=pending.id, generation=cast(UUID, pending.subject_reference_attachment.id),
                        ), {CONSUMER: store})
            current = await store.reference_attachment(org, slot.id)
            if not current:
                if edit:
                    raise ReferenceRefusalError("reference_slot_conflict", 409)
                continue
            removed.append(current.id)
            removal = edit or ReferenceEdit(
                operation_id=uuid5(params.operation_id, str(slot.id)), source=params.source, slot=slot, relation=relation,
            )
            action = ReferenceActionEnumEntity.by_code("detach")
            await store.add_reference_operation(ReferenceOperationCoreEntity.partial(
                id=removal.operation_id, organization_id=org, organization_code=str(ctx.get("user.organization")),
                reference_slot=AssociationOne(id=slot.id), subject_reference_attachment=AssociationOne(id=current.id),
                previous_reference_attachment=None, reference_action=AssociationOne(id=action.code, entity=action),
                expected_slot_version=slot.version, request_fingerprint=removal.fingerprint("detach"),
                state=ReferenceOperationLifecycle("saved"), actor_id=actor,
                next_retry_at=datetime.now(UTC), resulting_slot_version=slot.version + 1,
            ))
            await store.change_reference_attachment(org, slot.id, current.id, "current", "removed")
            await store.advance_reference_slot(org, slot.id, slot.version)
            await store.add_reference_step(org, removal.operation_id, current.id, "release")
        return {"removed": tuple(removed), "replay": False}

    @summary_aspect("Reject the entire change if the plugin refuses its business removal")
    async def retire_summary(self, params: RetireReferenceParams, state: BaseState, box: ToolsBox, connections: Connections) -> RetireReferenceResult:
        edit, local = params.detach, params.provider
        generation = cast(tuple[UUID, ...], state["removed"])[0] if edit else None
        if not state["replay"]:
            await box.run(WriteReferenceSourceAction, WriteReferenceSourceParams(
                organization_id=local.organization_id, operation_id=params.operation_id, source=params.source,
                action="detach" if edit else "remove", generation=generation, relation=edit.relation if edit else None,
                slot=edit.slot if edit else None,
            ), connections)
        if not edit:
            store = cast(ReferenceConsumerStorageWrapper, connections[CONSUMER])
            await store.close_reference_source(local.organization_id, local.consumer_organization_plugin_id, params.source.lifetime)
        return RetireReferenceResult(change=ReferenceChange(
            operation_id=params.operation_id, outcome="saved", generation=generation, slot_version=edit.slot.version + 1 if edit else None,
        ))
