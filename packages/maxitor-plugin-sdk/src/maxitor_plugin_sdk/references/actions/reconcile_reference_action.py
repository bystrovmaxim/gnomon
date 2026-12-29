"""Claim and reconcile one durable step without ever repeating an editor's save."""

from datetime import UTC, datetime, timedelta
from typing import Any, Literal, cast
from uuid import UUID, uuid4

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
from maxitor_plugin_sdk.installation_authority import InstallationAuthority
from maxitor_plugin_sdk.installation_write_storage import WRITE
from maxitor_plugin_sdk.references.actions.cancel_reference_attempt_action import (
    CancelReferenceAttemptAction,
    CancelReferenceAttemptParams,
)
from maxitor_plugin_sdk.references.actions.read_reference_evidence_action import (
    ReadReferenceEvidenceAction,
    ReadReferenceEvidenceParams,
    ReadReferenceEvidenceResult,
)
from maxitor_plugin_sdk.references.model.reference_step_core_entity import ReferenceStepCoreEntity
from maxitor_plugin_sdk.references.reference_refusal_error import ReferenceRefusalError
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain
from maxitor_plugin_sdk.references.storage.reference_consumer_storage import CONSUMER, ReferenceConsumerStorage
from maxitor_plugin_sdk.references.storage.reference_gateway import REFERENCE_GATEWAY, ReferenceGateway
from maxitor_plugin_sdk.roles import ServiceRole


class ReconcileReferenceParams(BaseParams):
    installation: InstallationAuthority = Field(description="Authority of this internal service attempt at scheduling")
    organization_id: UUID = Field(description="Organization of a due operation")
    consumer_organization_plugin_id: UUID = Field(description="Local installation")
    operation_id: UUID = Field(description="Original request to reconcile")
    generation: UUID = Field(description="Exact subject of this obligation")
    step_id: UUID = Field(description="Only this step may be claimed")
    retry: bool = Field(default=False, description="Revisit exhausted work on an authorized sweep")


class ReconcileReferenceResult(BaseResult):
    acknowledged: bool = Field(description="The current claim durably settled its step")


@meta(description="Resume a due obligation from the consumer's own evidence", domain=ReferencesDomain)
@check_roles(ServiceRole)
@connection(ReferenceConsumerStorage, key=CONSUMER, description="Local outcome and durable claims")
@connection(ReferenceGateway, key=REFERENCE_GATEWAY, description="Organization service transport")
@depends(CancelReferenceAttemptAction, mode=UseCase.extend, description="Fence a lost first attempt against a concurrent save")
@depends(ReadReferenceEvidenceAction, mode=UseCase.include, description="Read the exact committed outcome")
@depends(CheckInstallationWriteAction, mode=UseCase.include, description="Check the scheduled installation on every transaction")
class ReconcileReferenceAction(BaseAction[ReconcileReferenceParams, ReconcileReferenceResult]):
    @result_instance("claim", UUID, required=True)  # type: ignore[untyped-decorator]
    @result_instance("retries", int, required=True)  # type: ignore[untyped-decorator]
    @result_instance("step", ReferenceStepCoreEntity, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Re-read the outcome under admission and claim only the due generation")
    async def claim_aspect(self, params: ReconcileReferenceParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        store = cast(ReferenceConsumerStorage, connections[CONSUMER])
        org, consumer = params.organization_id, params.consumer_organization_plugin_id
        now, claim = datetime.now(UTC), uuid4()
        await store.begin()
        try:
            admission = await store.reference_admission(org, consumer)
            initial = await store.reference_operations(org, params.operation_id, generation=params.generation)
            if not admission or admission.state.current_state != "open" or not initial:
                raise ReferenceRefusalError("reference_unavailable", 409)
            await box.run(CheckInstallationWriteAction, CheckInstallationWriteParams(
                organization_id=org, installation_id=consumer,
            ), {WRITE: store})
            slot_id = cast(UUID, initial[0].reference_slot.id)
            source_id = cast(UUID, initial[0].reference_slot.reference_source.id)
            source = await store.reference_source(org, consumer, source_id, lock=True)
            slots = await store.reference_slots(org, source_id, slot_id, lock=True)
            attempts = await store.reference_operations(org, params.operation_id, slot_id, lock=True)
            if not all((source, slots, attempts)):
                raise ReferenceRefusalError("evidence_missing", 409)
            operation = attempts[0]
            due = params.retry if operation.next_retry_at is None else operation.next_retry_at <= now
            if not due:
                raise ReferenceRefusalError("not_due", 409)
            steps = await store.reference_steps(org, operation.id, lock=True)
            requested = (params.step_id, params.generation)
            chosen = next((row for row in steps if (row.id, row.reference_attachment.id) == requested), None)
            if not chosen or chosen.acknowledged_at:
                raise ReferenceRefusalError("not_due", 409)
            if (chosen.reference_step.code, operation.reference_action.code) == ("release", "replace"):
                if not any(
                    row.reference_step.code == "confirm" and row.reference_attachment.id == operation.subject_reference_attachment.id
                    and row.acknowledged_at for row in steps
                ):
                    raise ReferenceRefusalError("evidence_missing", 409)
            if not await store.claim_reference_step(org, chosen.id, claim, now + timedelta(seconds=30)):
                raise ReferenceRefusalError("not_due", 409)
            await store.commit()
        except BaseException:
            await store.rollback()
            raise
        return {"claim": claim, "retries": operation.retry_count, "step": chosen}

    @result_instance("claim", UUID, required=True)  # type: ignore[untyped-decorator]
    @result_instance("retries", int, required=True)  # type: ignore[untyped-decorator]
    @result_instance("step", ReferenceStepCoreEntity, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Cancel abandoned proposals locally under the same locks as a save before sending any proof")
    async def fence_aspect(self, params: ReconcileReferenceParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        step = cast(ReferenceStepCoreEntity, state["step"])
        if step.reference_step.code != "reserve":
            return {**state}
        org, consumer = params.organization_id, params.consumer_organization_plugin_id
        store = cast(ReferenceConsumerStorage, connections[CONSUMER])
        await store.begin()
        try:
            answer = await box.run(CancelReferenceAttemptAction, CancelReferenceAttemptParams(
                organization_id=org, consumer_organization_plugin_id=consumer,
                operation_id=params.operation_id, generation=params.generation, claim_id=cast(UUID, state["claim"]),
            ), {CONSUMER: store})
            if answer.change.outcome != "cancelled":
                raise ReferenceRefusalError("not_due", 409)
            steps = await store.reference_steps(org, params.operation_id, lock=True)
            cancel = next((row for row in steps if row.reference_step.code == "cancel" and row.reference_attachment.id == params.generation), None)
            if not cancel or not await store.claim_reference_step(
                org, cancel.id, cast(UUID, state["claim"]), datetime.now(UTC) + timedelta(seconds=30)
            ):
                raise ReferenceRefusalError("not_due", 409)
            await store.commit()
        except BaseException:
            await store.rollback()
            raise
        return {**state, "step": cancel}

    @result_instance("claim", UUID, required=True)  # type: ignore[untyped-decorator]
    @result_instance("retries", int, required=True)  # type: ignore[untyped-decorator]
    @result_instance("step", ReferenceStepCoreEntity, required=True)  # type: ignore[untyped-decorator]
    @result_instance("evidence", tuple, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Recover the terminal business outcome and leave unverifiable claims unresolved")
    async def proof_aspect(self, params: ReconcileReferenceParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        store = cast(ReferenceConsumerStorage, connections[CONSUMER])
        step = cast(ReferenceStepCoreEntity, state["step"])
        await store.begin()
        try:
            evidence = await box.run(ReadReferenceEvidenceAction, ReadReferenceEvidenceParams(
                organization_id=params.organization_id, consumer_organization_plugin_id=params.consumer_organization_plugin_id,
                operation_id=params.operation_id, generation=params.generation,
                step=cast(Literal["confirm", "release", "cancel"], step.reference_step.code),
            ), {CONSUMER: store})
            await store.commit()
        except ReferenceRefusalError:
            await store.rollback()
            return {**state, "evidence": ()}
        except BaseException:
            await store.rollback()
            raise
        return {**state, "evidence": (evidence,)}

    @result_instance("claim", UUID, required=True)  # type: ignore[untyped-decorator]
    @result_instance("retries", int, required=True)  # type: ignore[untyped-decorator]
    @result_instance("step", ReferenceStepCoreEntity, required=True)  # type: ignore[untyped-decorator]
    @result_instance("error", str, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Accept a terminal release for a delayed confirmation only with durable later removal")
    async def response_aspect(self, params: ReconcileReferenceParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        gateway = cast(ReferenceGateway, connections[REFERENCE_GATEWAY])
        step = cast(ReferenceStepCoreEntity, state["step"])
        error = "evidence_missing"
        for evidence in cast(tuple[ReadReferenceEvidenceResult, ...], state["evidence"]):
            try:
                answer = await gateway.settle(evidence)
            except ReferenceRefusalError as refusal:
                error = {401: "access_denied", 403: "access_denied", 404: "target_unavailable", 409: "reference_conflict"}.get(
                    refusal.status, "owner_unavailable"
                )
                continue
            if answer.operation_id != params.operation_id or answer.generation != params.generation:
                continue
            expected = {"confirm": "confirmed", "release": "released", "cancel": "cancelled"}[step.reference_step.code]
            if answer.state == answer.decision == expected or (
                expected == "confirmed" and answer.state == "released" and evidence.removal_proven
                and answer.decision in ("confirmed", "released")
            ):
                error = ""
        return {"claim": state["claim"], "retries": state["retries"], "step": step, "error": error}

    @summary_aspect("Compare the same claim before acknowledgement or a bounded retry")
    async def settlement_summary(self, params: ReconcileReferenceParams, state: BaseState, box: ToolsBox, connections: Connections) -> ReconcileReferenceResult:
        store = cast(ReferenceConsumerStorage, connections[CONSUMER])
        step = cast(ReferenceStepCoreEntity, state["step"])
        error = cast(str, state["error"]) or None
        delays = (1, 2, 4, 8, 16)
        retries = cast(int, state["retries"])
        due = datetime.now(UTC) + timedelta(seconds=delays[retries]) if error and retries < len(delays) else None
        await store.begin()
        try:
            admission = await store.reference_admission(params.organization_id, params.consumer_organization_plugin_id)
            if not admission or admission.state.current_state != "open":
                raise ReferenceRefusalError("reference_unavailable", 409)
            await box.run(CheckInstallationWriteAction, CheckInstallationWriteParams(
                organization_id=params.organization_id, installation_id=params.consumer_organization_plugin_id,
            ), {WRITE: store})
            recorded = await store.acknowledge_reference_step(
                params.organization_id, params.operation_id, step.id, cast(UUID, state["claim"]), error, due,
            )
            await store.commit()
        except BaseException:
            await store.rollback()
            raise
        return ReconcileReferenceResult(acknowledged=recorded and not error)
