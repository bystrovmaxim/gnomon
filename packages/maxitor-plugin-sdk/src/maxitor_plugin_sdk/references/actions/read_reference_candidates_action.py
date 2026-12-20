"""Return a bounded list of current candidate identities to core only."""

from base64 import urlsafe_b64decode
from typing import Any, cast
from uuid import UUID

from pydantic import Field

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
from maxitor_plugin_sdk.references.actions.check_reference_access_action import (
    CheckReferenceAccessAction,
    ReferenceAccessParams,
)
from maxitor_plugin_sdk.references.reference_bindings_controller import BINDINGS, ReferenceBindingsController
from maxitor_plugin_sdk.references.reference_candidate import ReferenceCandidate
from maxitor_plugin_sdk.references.reference_candidates_request import ReferenceCandidatesRequest
from maxitor_plugin_sdk.references.reference_object import ReferenceObject
from maxitor_plugin_sdk.references.reference_refusal_error import ReferenceRefusalError
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain
from maxitor_plugin_sdk.references.storage.reference_owner_storage import OWNER, ReferenceOwnerStorage
from maxitor_plugin_sdk.references.verified_reference_scope import VerifiedReferenceScope
from maxitor_plugin_sdk.roles import MemberRole


class ReadReferenceCandidatesParams(ReferenceCandidatesRequest, BaseParams):
    """An opaque locator scoped to the original refusal."""


class ReadReferenceCandidatesResult(BaseResult):
    target: ReferenceObject = Field(description="Exact live target authorized for the reader")
    candidates: tuple[ReferenceCandidate, ...] = Field(max_length=100, description="Pending visibility checks for core")


@meta(description="Read private blocking identities for the core's second visibility check", domain=ReferencesDomain)
@check_roles(MemberRole)
@connection(ReferenceOwnerStorage, key=OWNER, description="Plugin-local database")
@connection(ReferenceBindingsController, key=BINDINGS, description="Declared access bindings")
@depends(CheckReferenceAccessAction, mode=UseCase.include, description="Recheck the actor on the original lifetime")
class ReadReferenceCandidatesAction(BaseAction[ReadReferenceCandidatesParams, ReadReferenceCandidatesResult]):
    @result_instance("lifetime", UUID, required=True)  # type: ignore[untyped-decorator]
    @result_instance("scope", VerifiedReferenceScope, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Accept only the exact locator and installation addressed by the internal read")
    @context_requires("user.reference_scope", "user.reference_input")
    async def locator_aspect(self, params: ReadReferenceCandidatesParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView) -> dict[str, Any]:
        scope = ctx.get("user.reference_scope")
        request = ctx.get("user.reference_input")
        raw = urlsafe_b64decode(params.target_locator)
        if not isinstance(scope, VerifiedReferenceScope) or scope.purpose != "candidates":
            raise ReferenceRefusalError("not_found", 404)
        if (
            not isinstance(request, ReferenceCandidatesRequest) or params.target_locator != request.target_locator
            or raw[:32] != scope.organization_id.bytes + scope.owner_organization_plugin_id.bytes
        ):
            raise ReferenceRefusalError("not_found", 404)
        return {"lifetime": UUID(bytes=raw[32:]), "scope": scope}

    @summary_aspect("Verify the reader and pin the same live object before reading any blocking identities")
    async def candidates_summary(self, params: ReadReferenceCandidatesParams, state: BaseState, box: ToolsBox, connections: Connections) -> ReadReferenceCandidatesResult:
        scope = cast(VerifiedReferenceScope, state["scope"])
        store = cast(ReferenceOwnerStorage, connections[OWNER])
        org, owner, lifetime = scope.organization_id, scope.owner_organization_plugin_id, cast(UUID, state["lifetime"])
        await store.begin()
        try:
            admission = await store.reference_admission(scope.organization_id, scope.owner_organization_plugin_id)
            if admission is None or admission.state.current_state != "open":
                raise ReferenceRefusalError("not_found", 404)
            target = await store.reference_target(org, owner, lifetime)
            if target is None or target.closed_at is not None:
                raise ReferenceRefusalError("not_found", 404)
            await box.run(CheckReferenceAccessAction, ReferenceAccessParams(
                organization_id=org, target_type=target.target_type, target_key=target.target_key, purpose="read"
            ), connections)
            current = await store.reference_target(org, owner, lifetime, True)
            if current is None or current.closed_at is not None or current.target_key != target.target_key or current.target_type != target.target_type:
                raise ReferenceRefusalError("not_found", 404)
            rows = await store.reference_candidates(org, lifetime)
            await store.commit()
        except BaseException:
            await store.rollback()
            raise
        return ReadReferenceCandidatesResult(
            target=ReferenceObject(type=target.target_type, key=target.target_key, lifetime=lifetime),
            candidates=tuple(ReferenceCandidate(
                consumer_organization_plugin_id=row.consumer_organization_plugin_id,
                source=ReferenceObject(type=row.source_type, key=row.source_key, lifetime=row.reference_source_id),
                relation=row.relation, slot_id=row.reference_slot_id, slot_key=row.slot_key,
                generation=row.reference_attachment_id,
            ) for row in rows),
        )
