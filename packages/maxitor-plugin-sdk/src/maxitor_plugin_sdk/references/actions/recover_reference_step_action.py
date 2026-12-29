"""Check and re-drive one existing obligation without repeating a business edit."""

from typing import Any, cast
from uuid import UUID

from aoa.action_machine.context.context_view import ContextView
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
from maxitor_plugin_sdk.check_installation_write_action import (
    CheckInstallationWriteAction,
    CheckInstallationWriteParams,
)
from maxitor_plugin_sdk.installation_write_storage import WRITE
from maxitor_plugin_sdk.references.actions.read_reference_evidence_action import (
    ReadReferenceEvidenceAction,
    ReadReferenceEvidenceParams,
    ReadReferenceEvidenceResult,
)
from maxitor_plugin_sdk.references.reference_intervention_result import ReferenceInterventionResult
from maxitor_plugin_sdk.references.reference_operator_request import ReferenceOperatorRequest
from maxitor_plugin_sdk.references.reference_refusal_error import ReferenceRefusalError
from maxitor_plugin_sdk.references.reference_repair_proof import ReferenceRepairProof
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain
from maxitor_plugin_sdk.references.storage.reference_consumer_storage import CONSUMER, ReferenceConsumerStorage
from maxitor_plugin_sdk.references.storage.reference_gateway import REFERENCE_GATEWAY, ReferenceGateway
from maxitor_plugin_sdk.references.verified_reference_scope import VerifiedReferenceScope
from maxitor_plugin_sdk.roles import AdministratorRole


class RecoverReferenceStepParams(ReferenceOperatorRequest, BaseParams):
    """Trusted request for an exact existing operation."""


class RecoverReferenceStepResult(ReferenceInterventionResult, BaseResult):
    """Verification outcome, retry receipt or owner audit."""


@meta(description="Re-evaluate a protected operation on its original consumer", domain=ReferencesDomain)
@check_roles(AdministratorRole)
@connection(ReferenceConsumerStorage, key=CONSUMER, description="Read the original local decision")
@connection(ReferenceGateway, key=REFERENCE_GATEWAY, description="Re-deliver the original cancellation")
@depends(ReadReferenceEvidenceAction, mode=UseCase.extend, description="Re-derive the terminal cancellation")
@depends(CheckInstallationWriteAction, mode=UseCase.extend, description="Verify the signed installation under the organization lock")
class RecoverReferenceStepAction(BaseAction[RecoverReferenceStepParams, RecoverReferenceStepResult]):
    @result_instance("scope", VerifiedReferenceScope, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Verify operator intent and both installations")
    @context_requires("user.reference_scope", "user.reference_input")
    async def authority_aspect(
        self, params: RecoverReferenceStepParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView,
    ) -> dict[str, Any]:
        _ = state, box, connections
        scope = ctx.get("user.reference_scope")
        request = ctx.get("user.reference_input")
        if (not isinstance(scope, VerifiedReferenceScope) or scope.purpose != params.action or params.action == "pending"
                or not isinstance(request, ReferenceOperatorRequest) or request.model_dump() != params.model_dump()
        ):
            raise ReferenceRefusalError("not_found", 404)
        if ((params.owner_organization_plugin_id, params.consumer_organization_plugin_id)
                != (scope.owner_organization_plugin_id, scope.consumer_organization_plugin_id)):
            raise ReferenceRefusalError("not_found", 404)
        return {"scope": scope}

    @result_instance("outcome", str, required=True)  # type: ignore[untyped-decorator]
    @result_instance("proofs", tuple, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Verify durable evidence or schedule a pending step under local admission")
    async def decision_aspect(
        self, params: RecoverReferenceStepParams, state: BaseState, box: ToolsBox, connections: Connections,
    ) -> dict[str, Any]:
        store = cast(ReferenceConsumerStorage, connections[CONSUMER])
        scope = cast(VerifiedReferenceScope, state["scope"])
        organization = scope.organization_id
        consumer = cast(UUID, scope.consumer_organization_plugin_id)
        operation, generation = cast(UUID, params.operation_id), cast(UUID, params.generation)
        await store.begin()
        try:
            admission = await store.reference_admission(organization, consumer)
            if not admission or admission.state.current_state != "open":
                raise ReferenceRefusalError("reference_unavailable", 409)
            proofs: tuple[ReadReferenceEvidenceResult, ...] = ()
            if params.action == "reschedule":
                await box.run(CheckInstallationWriteAction, CheckInstallationWriteParams(
                    organization_id=organization, installation_id=consumer,
                ), {WRITE: store})
                scheduled = await store.schedule_reference_retry(
                    organization, consumer, params.owner_organization_plugin_id, operation, generation,
                )
                outcome = "scheduled" if scheduled else "refused"
            else:
                outcome = "missing"
                records = await store.reference_operations(organization, operation, generation=generation)
                if len(records) == 1 and records[0].state.current_state == "saved":
                    attachment = await store.reference_attachment(organization, cast(UUID, records[0].reference_slot.id), generation)
                    source = await store.reference_source(organization, consumer, cast(UUID, records[0].reference_slot.reference_source.id))
                    if attachment and source and attachment.owner_organization_plugin_id == params.owner_organization_plugin_id:
                        outcome = "live"
                elif len(records) == 1 and records[0].state.current_state == "cancelled":
                    evidence = await box.run(
                        ReadReferenceEvidenceAction, ReadReferenceEvidenceParams(
                            organization_id=organization, consumer_organization_plugin_id=consumer,
                            operation_id=operation, generation=generation, step="cancel",
                        ), {CONSUMER: store},
                    )
                    if evidence.owner_organization_plugin_id == params.owner_organization_plugin_id:
                        outcome, proofs = "cancelled", (evidence,)
            await store.commit()
        except BaseException:
            await store.rollback()
            raise
        return {"outcome": outcome, "proofs": proofs}

    @summary_aspect("Use a new service credential for the same cancellation after releasing all database locks")
    async def deliver_summary(
        self, params: RecoverReferenceStepParams, state: BaseState, box: ToolsBox, connections: Connections,
    ) -> RecoverReferenceStepResult:
        _ = box
        if params.action != "redeliver" or not state["proofs"]:
            return RecoverReferenceStepResult.model_validate({"outcome": state["outcome"]})
        evidence = cast(tuple[ReadReferenceEvidenceResult, ...], state["proofs"])[0]
        gateway = cast(ReferenceGateway, connections[REFERENCE_GATEWAY])
        proof = ReferenceRepairProof.model_validate({
            **evidence.settlement.model_dump(), "ticket": params.ticket, "attempt_id": params.attempt_id,
            "actor_id": params.actor_id, "expires": params.expires, "reason": params.reason,
        })
        return await gateway.repair(evidence, proof, RecoverReferenceStepResult)
