"""Obtain the declared owner identity or recheck the exact reserved proposal."""

from typing import Any, cast
from uuid import UUID

from pydantic import Field, SecretStr

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox
from maxitor_plugin_sdk.installation_authority import InstallationAuthority
from maxitor_plugin_sdk.references.reference_bindings_controller import BINDINGS, ReferenceBindingsController
from maxitor_plugin_sdk.references.reference_body import ReferenceBody
from maxitor_plugin_sdk.references.reference_provider import ReferenceProvider
from maxitor_plugin_sdk.references.reference_refusal_error import ReferenceRefusalError
from maxitor_plugin_sdk.references.reference_selection import ReferenceSelection
from maxitor_plugin_sdk.references.reference_target_request import ReferenceTargetRequest
from maxitor_plugin_sdk.references.reference_use import ReferenceUse
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain
from maxitor_plugin_sdk.references.storage.reference_gateway import REFERENCE_GATEWAY, ReferenceGateway
from maxitor_plugin_sdk.roles import MemberRole


class AuthorizeReferenceParams(BaseParams):
    edit: ReferenceSelection = Field(description="Member request")
    generation: UUID | None = Field(default=None, description="Existing proposal when requesting a reservation")
    provider: ReferenceProvider | None = Field(default=None, description="Previously resolved identities")


class AuthorizeReferenceResult(BaseResult):
    provider: ReferenceProvider = Field(description="Live direct connection")


@meta(description="Resolve the exact target or acquire a reservation under the member's authority", domain=ReferencesDomain)
@check_roles(MemberRole)
@connection(ReferenceGateway, key=REFERENCE_GATEWAY, description="Current authority and selected owner")
@connection(ReferenceBindingsController, key=BINDINGS, description="Declared use tuples")
class AuthorizeReferenceAction(BaseAction[AuthorizeReferenceParams, AuthorizeReferenceResult]):
    @result_instance("provider", ReferenceProvider, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Require an active direct use before contacting the owner's public route")
    @context_requires("user.organization", "user.credential", "user.installation")
    async def provider_aspect(self, params: AuthorizeReferenceParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView) -> dict[str, Any]:
        bindings = cast(ReferenceBindingsController, connections[BINDINGS])
        edit = params.edit
        if ReferenceUse(edit.owner, edit.target.type, edit.source.type, edit.relation) not in bindings.uses:
            raise ReferenceRefusalError("not_found", 404)
        gateway = cast(ReferenceGateway, connections[REFERENCE_GATEWAY])
        current = await gateway.discover(str(ctx.get("user.organization")), cast(SecretStr, ctx.get("user.credential")), edit.owner)
        authority = ctx.get("user.installation")
        if (
            not isinstance(authority, InstallationAuthority)
            or current.organization_id != authority.organization_id
            or current.consumer_organization_plugin_id != authority.installation_id
            or (params.provider is not None and current != params.provider)
        ):
            raise ReferenceRefusalError("not_found", 404)
        return {"provider": current}

    @result_instance("provider", ReferenceProvider, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Check the chosen lifetime or record the identity of this protected generation")
    @context_requires("user.organization", "user.credential")
    async def owner_aspect(self, params: AuthorizeReferenceParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView) -> dict[str, Any]:
        gateway = cast(ReferenceGateway, connections[REFERENCE_GATEWAY])
        code, bearer = str(ctx.get("user.organization")), cast(SecretStr, ctx.get("user.credential"))
        edit, current = params.edit, cast(ReferenceProvider, state["provider"])
        if params.generation is None:
            chosen = await gateway.resolve(code, bearer, current, ReferenceTargetRequest(
                type=edit.target.type, key=edit.target.key, source=edit.source.type, relation=edit.relation,
            ))
            if chosen != edit.target:
                raise ReferenceRefusalError("reference_lifetime_mismatch", 409)
        else:
            response = await gateway.reserve(code, bearer, current, ReferenceBody(
                operation_id=edit.operation_id, generation=params.generation,
                target=edit.target, source=edit.source, relation=edit.relation, slot=edit.slot,
            ))
            if (
                response.operation_id != edit.operation_id or response.generation != params.generation
                or response.state != "reserved" or response.decision != "reserved"
            ):
                raise ReferenceRefusalError("reference_operation_conflict", 409)
        return {"provider": current}

    @summary_aspect("Renew write authority immediately before the next local transaction")
    @context_requires("user.organization", "user.credential")
    async def check_summary(self, params: AuthorizeReferenceParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView) -> AuthorizeReferenceResult:
        gateway = cast(ReferenceGateway, connections[REFERENCE_GATEWAY])
        code, bearer = str(ctx.get("user.organization")), cast(SecretStr, ctx.get("user.credential"))
        if params.generation and await gateway.discover(code, bearer, params.edit.owner) != state["provider"]:
            raise ReferenceRefusalError("not_found", 404)
        await gateway.require_writable(code, bearer)
        return AuthorizeReferenceResult(provider=cast(ReferenceProvider, state["provider"]))
