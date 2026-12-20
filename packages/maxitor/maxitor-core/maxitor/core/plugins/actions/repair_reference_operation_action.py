"""Request re-delivery of the original irrevocable cancellation."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal, cast
from uuid import UUID

from maxitor.core.errors import ConflictError, CoreRefusalError
from maxitor.core.plugins.actions.authorize_reference_intervention_action import (
    AuthorizeReferenceInterventionAction,
    AuthorizeReferenceInterventionParams,
)
from maxitor.core.plugins.actions.pass_request_action import ORGANIZATION_CODE
from maxitor.core.plugins.gateways.reference_read_gateway import REFERENCE_READ, ReferenceReadGateway
from maxitor.core.plugins.plugin_tokens import PLUGIN_TOKENS_CONNECTION_KEY, PluginTokensController
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.reference_audit import ReferenceAudit
from maxitor.core.plugins.reference_unavailable_error import ReferenceUnavailableError
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from maxitor.core.roles import AccountRole
from maxitor.core.storage.reference_operator_storage import REFERENCE_OPERATORS, ReferenceOperatorStorage
from maxitor_plugin_sdk.references.reference_intervention_result import ReferenceInterventionResult
from maxitor_plugin_sdk.references.reference_operator_request import ReferenceOperatorRequest
from pydantic import Field

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.context.ctx_constants import Ctx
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


class RepairReferenceOperationParams(BaseParams):
    code: str = Field(pattern=ORGANIZATION_CODE)
    installation: UUID
    operation_id: UUID
    generation: UUID
    attempt_id: UUID
    observed: Literal["reserved"]
    review: str = Field(pattern="^[a-f0-9]{64}$")
    reason: str = Field(min_length=1, max_length=256, pattern=r"^[^\x00-\x1f]+$")


class RepairReferenceOperationResult(BaseResult):
    outcome: Literal["repaired"]
    audit: ReferenceAudit


@meta(description="Request re-delivery of the original irrevocable cancellation", domain=PluginsDomain)
@check_roles(AccountRole)
@connection(PluginRegistryStorage, key=REGISTRY, description="Guard the selected release and organization membership")
@connection(PluginTokensController, key=PLUGIN_TOKENS_CONNECTION_KEY, description="Bind each exact request and review")
@connection(ReferenceOperatorStorage, key=REFERENCE_OPERATORS, description="Deployment grants for this administrator")
@connection(ReferenceReadGateway, key=REFERENCE_READ, description="Read and reconcile only the reviewed selection")
@depends(AuthorizeReferenceInterventionAction, mode=UseCase.include, description="Reject an altered or stale review")
class RepairReferenceOperationAction(BaseAction[RepairReferenceOperationParams, RepairReferenceOperationResult]):
    @result_instance("attempt", AuthorizeReferenceInterventionParams, required=True)  # type: ignore[untyped-decorator]
    @result_instance("dispatch", tuple, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Bind the administrator, purpose and exact generation in the current selection period")
    @context_requires(Ctx.User.user_id, Ctx.User.session_id)
    async def authorize_aspect(
        self, params: RepairReferenceOperationParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView,
    ) -> dict[str, Any]:
        _ = state
        store = cast(PluginRegistryStorage, connections[REGISTRY])
        signer = cast(PluginTokensController, connections[PLUGIN_TOKENS_CONNECTION_KEY])
        actor = UUID(str(ctx.get(Ctx.User.user_id)))
        async with store.read_period(params.code) as oid:
            attempt = AuthorizeReferenceInterventionParams(
                **params.model_dump(exclude={"code", "reason"}), organization=UUID(oid), account=actor, command="repair",
            )
            policy = cast(ReferenceOperatorStorage, connections[REFERENCE_OPERATORS])
            try:
                pair = await box.run(
                    AuthorizeReferenceInterventionAction, attempt,
                    {key: connections[key] for key in (REGISTRY, PLUGIN_TOKENS_CONNECTION_KEY, REFERENCE_OPERATORS)},
                )
            except CoreRefusalError as error:
                policy.record(attempt, outcome="unavailable" if error.status == 503 else "refused", reason=error.reason)
                raise
            if not params.reason.strip():
                policy.record(attempt, outcome="refused", reason="reference_reason_required")
                raise ConflictError("reference_reason_required")
            expires = int(datetime.now(UTC).timestamp()) + 60
            ticket = signer.repair_ticket(
                pair.access, pair.owner, pair.consumer, params.operation_id, params.generation, actor, params.attempt_id,
                params.reason, expires,
            )
            request = ReferenceOperatorRequest(
                action="redeliver", owner_organization_plugin_id=params.installation, operation_id=params.operation_id,
                generation=params.generation, consumer_organization_plugin_id=UUID(pair.consumer.installation),
                actor_id=actor, reason=params.reason, attempt_id=params.attempt_id, ticket=ticket, expires=expires,
            )
            body = request.model_dump_json(exclude_none=True).encode()
            token = signer.issue_reference_read(
                access=pair.access, account=str(actor), session=str(ctx.get(Ctx.User.session_id)), code=params.code,
                owner=pair.owner, consumer=pair.consumer, body=body, purpose=request.action,
            )
            path = f"/p/{pair.consumer.name}/api/{params.code}/references/v1/{request.action}"
        return {"attempt": attempt, "dispatch": (pair.address, path, token, body)}

    @summary_aspect("Contact the original installation outside the transaction and check its recorded result")
    @context_requires(Ctx.User.user_id)
    async def dispatch_summary(
        self, params: RepairReferenceOperationParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView,
    ) -> RepairReferenceOperationResult:
        _ = box
        attempt = cast(AuthorizeReferenceInterventionParams, state["attempt"])
        policy = cast(ReferenceOperatorStorage, connections[REFERENCE_OPERATORS])
        gateway = cast(ReferenceReadGateway, connections[REFERENCE_READ])
        response = await gateway.query(*cast(tuple[str, str, str, bytes], state["dispatch"]))
        try:
            result = ReferenceInterventionResult.model_validate_json(response or b"")
        except ValueError:
            policy.record(attempt, outcome="unavailable", reason="reference_unavailable")
            raise ReferenceUnavailableError("reference_unavailable") from None
        if result.outcome != "repaired" or result.recorded_at is None:
            policy.record(attempt, outcome="refused", reason="reference_review_stale")
            raise ConflictError("reference_review_stale")
        policy.record(attempt, outcome="repaired", reason="cancelled")
        return RepairReferenceOperationResult(
            outcome="repaired",
            audit=ReferenceAudit(operator=str(ctx.get(Ctx.User.user_id)), recorded_at=result.recorded_at, reason=params.reason),
        )
