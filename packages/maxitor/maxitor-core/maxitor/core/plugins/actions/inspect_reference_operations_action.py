"""Review outstanding protection without exposing source labels or granting intervention."""

from __future__ import annotations

import json
import logging
from typing import Any, Literal, cast
from uuid import UUID, uuid4

from maxitor.core.errors import ConflictError, NotAllowedError, OrganizationNotFoundError
from maxitor.core.plugins.actions.pass_request_action import ORGANIZATION_CODE
from maxitor.core.plugins.actions.read_plugin_access_action import (
    AccessParams,
    LiveAccessResult,
    ReadPluginAccessAction,
)
from maxitor.core.plugins.actions.resolve_plugin_connections_action import Selection
from maxitor.core.plugins.gateways.reference_read_gateway import REFERENCE_READ, ReferenceReadGateway
from maxitor.core.plugins.plugin_tokens import PLUGIN_TOKENS_CONNECTION_KEY, PluginTokensController
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.reference_review import ReferenceReview
from maxitor.core.plugins.reference_unavailable_error import ReferenceUnavailableError
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from maxitor.core.roles import AccountRole
from maxitor.core.storage.reference_operator_storage import REFERENCE_OPERATORS, ReferenceOperatorStorage
from maxitor_plugin_sdk.references.pending_reference import PendingReference
from maxitor_plugin_sdk.references.reference_intervention_result import ReferenceInterventionResult
from maxitor_plugin_sdk.references.reference_operator_request import ReferenceOperatorRequest
from pydantic import Field, TypeAdapter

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


class InspectReferenceOperationsParams(BaseParams):
    organization: str = Field(pattern=ORGANIZATION_CODE)
    installation: UUID
    operation_id: UUID | None = None
    generation: UUID | None = None


class InspectReferenceOperationsResult(BaseResult):
    operations: tuple[ReferenceReview, ...]
    can_retry: bool
    can_repair: bool


@meta(description="Inspect unresolved references on a selected owner", domain=PluginsDomain)
@check_roles(AccountRole)
@connection(PluginRegistryStorage, key=REGISTRY, description="Guard the selected release and organization membership")
@connection(PluginTokensController, key=PLUGIN_TOKENS_CONNECTION_KEY, description="Bind each exact request and review")
@connection(ReferenceOperatorStorage, key=REFERENCE_OPERATORS, description="Deployment grants for this administrator")
@connection(ReferenceReadGateway, key=REFERENCE_READ, description="Read and reconcile only the reviewed selection")
@depends(ReadPluginAccessAction, mode=UseCase.include, description="Check live administration before and after remote reads")
class InspectReferenceOperationsAction(BaseAction[InspectReferenceOperationsParams, InspectReferenceOperationsResult]):
    @result_instance("access", LiveAccessResult, required=True)  # type: ignore[untyped-decorator]
    @result_instance("owner", Selection, required=True)  # type: ignore[untyped-decorator]
    @result_instance("records", tuple, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Restrict inspection to the exact selected owner and a currently authorized administrator")
    @context_requires(Ctx.User.user_id, Ctx.User.session_id)
    async def owner_aspect(
        self, params: InspectReferenceOperationsParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView,
    ) -> dict[str, Any]:
        _ = state
        store = cast(PluginRegistryStorage, connections[REGISTRY])
        policy = cast(ReferenceOperatorStorage, connections[REFERENCE_OPERATORS])
        signer = cast(PluginTokensController, connections[PLUGIN_TOKENS_CONNECTION_KEY])
        gateway = cast(ReferenceReadGateway, connections[REFERENCE_READ])
        actor = str(ctx.get(Ctx.User.user_id))
        if (params.operation_id is None) != (params.generation is None):
            raise ConflictError("reference_review_stale")
        async with store.read_period(params.organization) as oid:
            current = await box.run(ReadPluginAccessAction, AccessParams(organization=oid, account=actor), {REGISTRY: store})
            if "administrator" not in current.roles or not policy.allows(UUID(oid), UUID(actor), "inspect"):
                logging.warning("Reference inspection denied for account %s in %s", actor, oid)
                raise NotAllowedError("forbidden")
            owner = next((s for s in current.selections if s.installation == str(params.installation)), None)
            if not owner or not owner.approved or not owner.references.targets or current.by_id(owner.passport_id) != owner:
                raise OrganizationNotFoundError("not_found")
            process = await store.running(owner.version_id, "backend")
            if not process or not process.address:
                raise ReferenceUnavailableError("reference_unavailable")
            data = ReferenceOperatorRequest(action="pending", owner_organization_plugin_id=params.installation)
            body = data.model_dump_json(exclude_none=True).encode()
            token = signer.issue_reference_read(
                access=current, account=actor, session=str(ctx.get(Ctx.User.session_id)), code=params.organization,
                owner=owner, consumer=None, body=body, purpose=data.action,
            )
        path = f"/p/{owner.name}/api/{params.organization}/references/v1/pending"
        response = await gateway.query(process.address, path, token, body)
        try:
            records = TypeAdapter(tuple[PendingReference, ...]).validate_python(json.loads(response or b"")["records"])
            if len(records) > 32 or len({(r.generation, r.operation_id) for r in records}) != len(records):
                raise ValueError
        except (ValueError, KeyError, TypeError):
            logging.warning("Reference inventory unavailable for %s in %s", owner.installation, oid)
            raise ReferenceUnavailableError("reference_unavailable") from None
        if params.operation_id:
            records = tuple(r for r in records if (r.operation_id, r.generation) == (params.operation_id, params.generation))
            if len(records) != 1:
                raise ConflictError("reference_review_stale")
        return {"access": current, "owner": owner, "records": records}

    @result_instance("decision", str, required=True)  # type: ignore[untyped-decorator]
    @result_instance("access", LiveAccessResult, required=True)  # type: ignore[untyped-decorator]
    @result_instance("owner", Selection, required=True)  # type: ignore[untyped-decorator]
    @result_instance("records", tuple, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Ask only the original consumer for a terminal decision on a specific generation")
    @context_requires(Ctx.User.user_id, Ctx.User.session_id)
    async def verify_aspect(
        self, params: InspectReferenceOperationsParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView,
    ) -> dict[str, Any]:
        current = cast(LiveAccessResult, state["access"])
        owner = cast(Selection, state["owner"])
        records = cast(tuple[PendingReference, ...], state["records"])
        result = {"access": current, "owner": owner, "records": records, "decision": "unknown"}
        if not params.operation_id:
            return result
        record = records[0]
        actor = str(ctx.get(Ctx.User.user_id))
        store = cast(PluginRegistryStorage, connections[REGISTRY])
        signer = cast(PluginTokensController, connections[PLUGIN_TOKENS_CONNECTION_KEY])
        gateway = cast(ReferenceReadGateway, connections[REFERENCE_READ])
        async with store.read_period(params.organization) as oid:
            fresh = await box.run(ReadPluginAccessAction, AccessParams(organization=oid, account=actor), {REGISTRY: store})
            if current != fresh:
                raise ConflictError("reference_review_stale")
            consumer = next((x for x in fresh.selections if x.installation == str(record.consumer_organization_plugin_id)), None)
            if not consumer or not consumer.approved or owner.passport_id not in fresh.providers(consumer.passport_id):
                raise ReferenceUnavailableError("reference_unavailable")
            process = await store.running(consumer.version_id, "backend")
            if not process or not process.address:
                raise ReferenceUnavailableError("reference_unavailable")
            request = ReferenceOperatorRequest(
                action="evidence", owner_organization_plugin_id=params.installation, operation_id=record.operation_id,
                generation=record.generation, consumer_organization_plugin_id=record.consumer_organization_plugin_id,
            )
            body = request.model_dump_json(exclude_none=True).encode()
            token = signer.issue_reference_read(
                access=current, account=actor, session=str(ctx.get(Ctx.User.session_id)), code=params.organization,
                owner=owner, consumer=consumer, body=body, purpose=request.action,
            )
        path = f"/p/{consumer.name}/api/{params.organization}/references/v1/evidence"
        response = await gateway.query(process.address, path, token, body)
        try:
            statement = ReferenceInterventionResult.model_validate_json(response or b"")
            if statement.outcome not in {"live", "missing", "cancelled"}:
                raise ValueError
        except ValueError:
            logging.warning("Reference decision unavailable for %s in %s", record.operation_id, oid)
            raise ReferenceUnavailableError("reference_unavailable") from None
        result["decision"] = statement.outcome
        return result

    @summary_aspect("Issue a distinct review for each generation only while both selections still match")
    @context_requires(Ctx.User.user_id)
    async def review_summary(
        self, params: InspectReferenceOperationsParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView,
    ) -> InspectReferenceOperationsResult:
        store = cast(PluginRegistryStorage, connections[REGISTRY])
        policy = cast(ReferenceOperatorStorage, connections[REFERENCE_OPERATORS])
        signer = cast(PluginTokensController, connections[PLUGIN_TOKENS_CONNECTION_KEY])
        actor = str(ctx.get(Ctx.User.user_id))
        owner = cast(Selection, state["owner"])
        outcome = cast(Literal["unknown", "cancelled", "live", "missing"], state["decision"])
        async with store.read_period(params.organization) as oid:
            access = await box.run(ReadPluginAccessAction, AccessParams(organization=oid, account=actor), {REGISTRY: store})
            if access != state["access"] or not policy.allows(UUID(oid), UUID(actor), "inspect"):
                raise ConflictError("reference_review_stale")
            reviews = []
            for record in cast(tuple[PendingReference, ...], state["records"]):
                consumer = next((s for s in access.selections if s.installation == str(record.consumer_organization_plugin_id)), None)
                if not consumer or not consumer.approved or owner.passport_id not in access.providers(consumer.passport_id):
                    raise ReferenceUnavailableError("reference_unavailable")
                attempt = uuid4()
                review = signer.review_proof([
                    "reference", actor, access.identity(owner), access.identity(consumer), str(record.operation_id),
                    str(record.generation), str(attempt), "reserved", outcome,
                ])
                reviews.append(ReferenceReview(
                    consumer=consumer.name, operation_id=record.operation_id, generation=record.generation, observed="reserved",
                    decision=outcome, attempt_id=attempt, attempted_at=record.attempted_at, review=review,
                ))
        return InspectReferenceOperationsResult(
            operations=tuple(reviews), can_retry=policy.allows(UUID(oid), UUID(actor), "retry"),
            can_repair=policy.allows(UUID(oid), UUID(actor), "repair"),
        )
