"""Issue one hop for an exact request. Its destination rechecks the same facts before dispatch."""

from __future__ import annotations

import base64
import hmac
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, Literal, cast
from urllib.parse import unquote
from uuid import UUID

from maxitor.core.errors import NotAllowedError, OrganizationNotFoundError, PluginNotRunningError, SignInRefusedError
from maxitor.core.plugins.actions.check_plugin_caller_action import CallerParams, CallerResult, CheckPluginCallerAction
from maxitor.core.plugins.actions.check_plugin_page_action import CheckPluginPageAction, PageCheckParams
from maxitor.core.plugins.actions.pass_request_action import ORGANIZATION_CODE, PLUGIN_NAME
from maxitor.core.plugins.plugin_tokens import PLUGIN_TOKENS_CONNECTION_KEY, PluginTokensController
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.reference_request_error import ReferenceRequestError
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import PluginRegistryStorageWrapper
from maxitor.core.presence.registry import PRESENCE_CONNECTION_KEY, PresenceRegistryController
from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID
from maxitor_plugin_sdk.references.declarations import target_compatible
from maxitor_plugin_sdk.references.reference_body import ReferenceBody
from maxitor_plugin_sdk.references.reference_repair_proof import ReferenceRepairProof
from maxitor_plugin_sdk.references.reference_request import MAX_REFERENCE_BYTES, ReferenceRequest
from maxitor_plugin_sdk.references.reference_target_request import ReferenceTargetRequest
from maxitor_plugin_sdk.references.verified_reference_scope import INTERNAL, SETTLEMENT, VerifiedReferenceScope
from pydantic import Field, SecretStr

from aoa.action_machine.auth import GuestRole
from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class RouteParams(BaseParams):
    organization: str = Field(pattern=ORGANIZATION_CODE)
    plugin: str = Field(pattern=PLUGIN_NAME)
    method: str = Field(pattern="^[A-Z]{3,12}$")
    scope: str = Field(min_length=1, max_length=8192)
    body: str = Field(default="", repr=False, max_length=4 * ((MAX_REFERENCE_BYTES + 2) // 3),
                      description="Base64 of the exact bytes on a reserved reference route")


class ExchangeParams(RouteParams):
    token: SecretStr = Field(min_length=1, max_length=4096)
    write: bool = False
    kind: Literal["backend", "frontend"]


class ExchangeResult(BaseResult):
    token: str = Field(repr=False)
    address: str


class DirectParams(ExchangeParams):
    locked: str
    recipient: str | None = None


class DirectResult(BaseResult):
    caller: CallerResult
    destination: str
    release: str
    scope: str
    reference: VerifiedReferenceScope | None = None


@meta(description="Validate an exact direct destination against current periods", domain=PluginsDomain)
@check_roles(GuestRole)
@depends(CheckPluginCallerAction, mode=UseCase.include, description="Check live origin and current write mode")
@connection(PluginRegistryStorageWrapper, key=REGISTRY, description="Guarded declarations")
@connection(PluginTokensController, key=PLUGIN_TOKENS_CONNECTION_KEY, description="Signed credential")
@connection(PresenceRegistryController, key=PRESENCE_CONNECTION_KEY, description="Current tab")
class AuthorizeDelegationAction(BaseAction[DirectParams, DirectResult]):
    @result_instance("caller", CallerResult, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Bind the signed origin to the exact organization and normalized method and path")
    async def route_aspect(
        self, params: DirectParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        _ = state
        path = params.scope.partition("?")[0]
        root = "/p/" + params.plugin + ("/api/" if params.kind == "backend" else "/") + params.organization
        write = params.method not in ("GET", "HEAD", "OPTIONS")
        if params.write != write:
            raise NotAllowedError("method_mismatch")
        if (
            not (path == root or path.startswith(root + "/"))
            or "#" in params.scope
            or "//" in path
            or any(unquote(p) in (".", "..") or "/" in unquote(p) or "\\" in unquote(p) for p in path.split("/"))
        ):
            raise OrganizationNotFoundError("not_found")
        caller = await box.run(
            CheckPluginCallerAction,
            CallerParams(
                code=params.organization,
                organization=params.locked,
                token=params.token,
                delegated=params.recipient is not None,
                write=write,
            ),
            connections,
        )
        return {"caller": caller}

    @cast(Callable[[Any], Any], result_instance("caller", CallerResult))
    @cast(Callable[[Any], Any], result_instance("request", ReferenceRequest, required=False, opaque=True))
    @regular_aspect("Recognize reference routes and confine settlement requests to service principals")
    async def request_aspect(self, params: DirectParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        caller = cast(CallerResult, state["caller"])
        root = f"/p/{params.plugin}/api/{params.organization}"
        prefix = root + "/references/v1"
        path = unquote(params.scope.partition("?")[0])
        if params.kind != "backend" or not (path == prefix or path.startswith(prefix + "/")):
            if params.body:
                raise ReferenceRequestError("invalid_reference_request")
            return {"caller": caller}
        try:
            request = ReferenceRequest.parse(
                params.method, params.scope, base64.b64decode(params.body, validate=True), root=root,
            )
        except (ValueError, RecursionError):
            raise ReferenceRequestError("invalid_reference_request") from None
        service = caller.access.roles == ("service",)
        if request.purpose in INTERNAL or service != (request.purpose in SETTLEMENT):
            raise SignInRefusedError("unauthorized")
        return {"caller": caller, "request": request}

    @result_instance("caller", CallerResult, required=True)  # type: ignore[untyped-decorator]
    @result_instance("reference", dict, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Bind the original principal and one declared use to this exact reference request")
    async def reference_aspect(self, params: DirectParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        caller = cast(CallerResult, state["caller"])
        if "request" not in state:
            return {"caller": caller, "reference": {}}
        request = cast(ReferenceRequest, state["request"])
        service = caller.access.roles == ("service",)
        target = caller.access.named(params.plugin)
        origin = caller.origin
        uses = [
            use for use in origin.references.uses
            if use.owner == target.passport_id and target_compatible(origin.references, use, target.references)
        ]
        value = request.value
        if isinstance(value, ReferenceRepairProof):
            now = int(datetime.now(UTC).timestamp())
            tokens = cast(PluginTokensController, connections[PLUGIN_TOKENS_CONNECTION_KEY])
            if not now <= value.expires <= now + 60 or not hmac.compare_digest(value.ticket, tokens.repair_ticket(
                caller.access, target, origin, value.operation_id, value.generation,
                value.actor_id, value.attempt_id, value.reason, value.expires,
            )):
                raise SignInRefusedError("unauthorized")
        if isinstance(value, ReferenceBody):
            uses = [u for u in uses if (u.target, u.source, u.relation) == (value.target.type, value.source.type, value.relation)]
        elif isinstance(value, ReferenceTargetRequest):
            uses = [u for u in uses if (u.target, u.source, u.relation) == (value.type, value.source, value.relation)]
        if not uses or target.period is None or origin.period is None:
            raise OrganizationNotFoundError("not_found")
        binding = VerifiedReferenceScope(
            organization_id=UUID(caller.access.organization),
            user_id=None if service else UUID(caller.access.membership.partition("/")[0]),
            owner_organization_plugin_id=UUID(target.installation), owner_release_id=UUID(target.version_id),
            owner_period=target.period, consumer_organization_plugin_id=UUID(origin.installation),
            consumer_release_id=UUID(origin.version_id), consumer_period=origin.period,
            purpose=request.purpose, request_digest=request.digest,
        )
        return {"caller": caller, "reference": binding.model_dump(mode="json")}

    @summary_aspect("Require the current direct connection and the exact release and request proof")
    async def decision_summary(
        self, params: DirectParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> DirectResult:
        _ = box
        caller = cast(CallerResult, state["caller"])
        tokens = cast(PluginTokensController, connections[PLUGIN_TOKENS_CONNECTION_KEY])
        target = caller.access.named(params.plugin)
        if (
            target.passport_id == JOURNAL_ID
            or target.generation
            or target.passport_id not in caller.access.providers(caller.origin.passport_id)
        ):
            raise OrganizationNotFoundError("not_found")
        if tokens.review_proof(caller.access.direct_periods(caller.origin)) != caller.claims["edges"]:
            raise SignInRefusedError("unauthorized")
        reference = cast(dict[str, Any], state["reference"]) or None
        evidence: list[Any] = [caller.access.identity(target), params.kind, params.method, params.scope, params.write]
        if reference:
            evidence.append(reference)
        proof = tokens.review_proof(evidence)
        if params.recipient is not None and (
            params.recipient != target.version_id
            or caller.claims["aud"] != target.passport_id
            or caller.claims.get("scope") != proof
            or caller.claims.get("reference") != reference
        ):
            raise SignInRefusedError("unauthorized")
        return DirectResult(
            caller=caller, destination=target.passport_id, release=target.version_id, scope=proof,
            reference=VerifiedReferenceScope.model_validate(reference) if reference else None,
        )


@meta(description="Exchange an original bearer for a single request to a direct dependency", domain=PluginsDomain)
@check_roles(GuestRole)
@connection(PluginRegistryStorage, key=REGISTRY, description="Guarded routing")
@connection(PluginTokensController, key=PLUGIN_TOKENS_CONNECTION_KEY, description="Sign one request")
@connection(PresenceRegistryController, key=PRESENCE_CONNECTION_KEY, description="Current tab")
@depends(AuthorizeDelegationAction, mode=UseCase.include, description="Verify the direct link")
@depends(CheckPluginPageAction, mode=UseCase.extend, description="Check frontend page access")
class ExchangeTokenAction(BaseAction[ExchangeParams, ExchangeResult]):
    @result_instance("reviewed", list, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Check delegated frontend paths without holding locks during list reads")
    async def frontend_aspect(
        self, params: ExchangeParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        _ = state
        if params.kind == "backend":
            return {"reviewed": []}
        store = cast(PluginRegistryStorage, connections[REGISTRY])
        async with store.read_period(params.organization, if_missing=SignInRefusedError("unauthorized")) as oid:
            direct = await box.run(
                AuthorizeDelegationAction, DirectParams(**params.model_dump(), locked=oid), connections
            )
        caller = direct.caller
        if "service" in caller.access.roles:
            raise OrganizationNotFoundError("not_found")
        rest = params.scope.partition("?")[0].removeprefix(f"/p/{params.plugin}/{params.organization}")
        await box.run(
            CheckPluginPageAction,
            PageCheckParams(
                access=caller.access,
                account=caller.claims["sub"],
                session=caller.claims["sid"],
                code=params.organization,
                page="/" + params.plugin + rest.rstrip("/"),
                installations={
                    item.name: UUID(item.installation)
                    for item in caller.access.selections
                    if item.passport_id in caller.access.providers(caller.origin.passport_id)
                },
            ),
            {REGISTRY: store, PLUGIN_TOKENS_CONNECTION_KEY: connections[PLUGIN_TOKENS_CONNECTION_KEY]},
        )
        return {"reviewed": [direct]}

    @summary_aspect("Resolve the process last and cap delegation at the caller's original expiry")
    async def exchange_summary(
        self, params: ExchangeParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> ExchangeResult:
        store = cast(PluginRegistryStorage, connections[REGISTRY])
        tokens = cast(PluginTokensController, connections[PLUGIN_TOKENS_CONNECTION_KEY])
        async with store.read_period(params.organization, if_missing=SignInRefusedError("unauthorized")) as oid:
            direct = await box.run(
                AuthorizeDelegationAction, DirectParams(**params.model_dump(), locked=oid), connections
            )
            if state["reviewed"] and state["reviewed"] != [direct]:
                raise OrganizationNotFoundError("not_found")
            process = await store.running(direct.release, params.kind)
            if not process or not process.address:
                raise PluginNotRunningError("not_running")
            claims = direct.caller.claims
            bearer = tokens.issue(
                direct.destination,
                claims["sub"],
                claims["sid"],
                params.organization,
                claims["roles"],
                datetime.now(UTC),
                authority=direct.caller.access.authorities[direct.caller.access.by_id(direct.destination).installation],
                tab=claims.get("tab"),
                tab_revision=claims.get("tab_revision", 0),
                binding=claims["binding"],
                edges=claims["edges"],
                source=direct.caller.origin.passport_id,
                scope=direct.scope,
                reference=direct.reference,
                expires=claims["exp"],
            )
            return ExchangeResult(token=bearer, address=process.address)
