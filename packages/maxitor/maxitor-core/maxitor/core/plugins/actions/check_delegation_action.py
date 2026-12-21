"""A backend receives only a live yes or a refusal."""

import base64
from typing import Any, cast

from maxitor.core.errors import OrganizationNotFoundError, SignInRefusedError
from maxitor.core.plugins.actions.check_plugin_caller_action import CallerParams, CheckPluginCallerAction
from maxitor.core.plugins.actions.exchange_token_action import AuthorizeDelegationAction, DirectParams, RouteParams
from maxitor.core.plugins.actions.read_plugin_access_action import AccessParams, ReadPluginAccessAction
from maxitor.core.plugins.plugin_tokens import PLUGIN_TOKENS_CONNECTION_KEY, PluginTokensController
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from maxitor.core.presence.registry import PRESENCE_CONNECTION_KEY, PresenceRegistryController
from maxitor_plugin_sdk.references.declarations import target_compatible
from maxitor_plugin_sdk.references.reference_request import ReferenceRequest
from maxitor_plugin_sdk.references.reference_sources_request import ReferenceSourcesRequest
from maxitor_plugin_sdk.references.reference_use import ReferenceUse
from maxitor_plugin_sdk.references.verified_reference_scope import INTERNAL, OPERATOR, VerifiedReferenceScope
from pydantic import Field, SecretStr

from aoa.action_machine.auth import GuestRole
from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class VerifyDelegationParams(RouteParams):
    release: str = Field(min_length=1, max_length=128)


class AcceptedDelegationResult(BaseResult):
    accepted: bool


@meta(description="Recheck a delegated request at the selected provider", domain=PluginsDomain)
@check_roles(GuestRole)
@depends(CheckPluginCallerAction, mode=UseCase.extend, description="Recheck direct and service credentials at the recipient")
@depends(AuthorizeDelegationAction, mode=UseCase.extend, description="Validate the actual method and target for one hop")
@depends(ReadPluginAccessAction, mode=UseCase.extend, description="Recheck the internal reader and current releases")
@connection(PluginRegistryStorage, key=REGISTRY, description="Current registry")
@connection(PluginTokensController, key=PLUGIN_TOKENS_CONNECTION_KEY, description="Verify delegation")
@connection(PresenceRegistryController, key=PRESENCE_CONNECTION_KEY, description="Live tab")
class CheckDelegationAction(BaseAction[VerifyDelegationParams, AcceptedDelegationResult]):
    @result_instance("inspection", dict, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Accept only a dedicated core credential for each of the two internal read routes")
    @context_requires("user.credential")
    async def inspection_aspect(
        self, params: VerifyDelegationParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView,
    ) -> dict[str, Any]:
        _ = state, box
        root = f"/p/{params.plugin}/api/{params.organization}"
        if params.scope not in {root + "/references/v1/" + route for route in INTERNAL}:
            return {"inspection": {}}
        tokens = cast(PluginTokensController, connections[PLUGIN_TOKENS_CONNECTION_KEY])
        claims = tokens.read(cast(SecretStr, ctx.get("user.credential")).get_secret_value())
        if (
            not claims or claims.get("purpose") != "reference-read" or claims["org"] != params.organization
            or claims["roles"] not in (["member"], ["member", "administrator"])
        ):
            raise SignInRefusedError("unauthorized")
        if (
            not isinstance(claims["sub"], str) or claims["sub"].startswith(("core:", "plugin:"))
            or not isinstance(claims["sid"], str) or not claims["sid"]
        ):
            raise SignInRefusedError("unauthorized")
        if (
            any(not isinstance(claims[k], int) or isinstance(claims[k], bool) for k in ("iat", "exp"))
            or not 0 < claims["exp"] - claims["iat"] <= 60
            or {"source", "scope", "receiver", "journal"} & claims.keys()
        ):
            raise SignInRefusedError("unauthorized")
        try:
            binding = VerifiedReferenceScope.model_validate(claims["reference"])
            request = ReferenceRequest.parse(
                params.method, params.scope, base64.b64decode(params.body, validate=True), root=root,
            )
            pair = request.inspection_pair(binding.organization_id)
            if (
                request.digest != binding.request_digest or request.purpose != binding.purpose
                or pair != (binding.owner_organization_plugin_id, binding.consumer_organization_plugin_id)
            ):
                raise ValueError
        except (KeyError, ValueError, RecursionError):
            raise SignInRefusedError("unauthorized") from None
        return {"inspection": {"claims": claims, "binding": binding, "request": request}}

    @result_instance("internal", bool, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Recheck the reader, target owner, consumer and exact visible source uses under the lifecycle guard")
    async def reader_aspect(
        self, params: VerifyDelegationParams, state: BaseState, box: ToolsBox, connections: Connections,
    ) -> dict[str, Any]:
        evidence = cast(dict[str, Any], state["inspection"])
        if not evidence:
            return {"internal": False}
        claims = evidence["claims"]
        binding = cast(VerifiedReferenceScope, evidence["binding"])
        request = cast(ReferenceRequest, evidence["request"])
        tokens = cast(PluginTokensController, connections[PLUGIN_TOKENS_CONNECTION_KEY])
        registry = cast(PresenceRegistryController, connections[PRESENCE_CONNECTION_KEY])
        store = cast(PluginRegistryStorage, connections[REGISTRY])
        async with store.read_period(params.organization, if_missing=SignInRefusedError("unauthorized")) as oid:
            registry.require_request(oid, claims["sub"], claims["sid"], None, None, False)
            access = await box.run(
                ReadPluginAccessAction, AccessParams(organization=oid, account=claims["sub"]), {REGISTRY: store},
            )
            receiver = access.named(params.plugin)
            expected = access.authorities[receiver.installation].model_dump(mode="json")
            if any(claims.get(name) != value for name, value in expected.items()):
                raise SignInRefusedError("unauthorized")
            matches = [s for s in access.selections if s.installation == str(binding.owner_organization_plugin_id)]
            if len(matches) != 1:
                raise OrganizationNotFoundError("not_found")
            owner = access.by_id(matches[0].passport_id)
            reader = (oid, access.membership.partition("/")[0], list(access.roles), receiver.passport_id)
            if reader != (str(binding.organization_id), str(binding.user_id), claims["roles"], claims["aud"]):
                raise SignInRefusedError("unauthorized")
            releases = (receiver.version_id, owner.version_id, owner.period)
            if (
                releases != (params.release, str(binding.owner_release_id), binding.owner_period)
                or not owner.references.targets
                or tokens.review_proof([access.identity(owner), access.identity(receiver)]) != claims.get("binding")
            ):
                raise SignInRefusedError("unauthorized")
            value = request.value
            if binding.purpose in OPERATOR and "administrator" not in access.roles:
                raise SignInRefusedError("unauthorized")
            if isinstance(value, ReferenceSourcesRequest) or binding.purpose in {"evidence", "reschedule", "redeliver"}:
                consumer = (str(binding.consumer_organization_plugin_id), str(binding.consumer_release_id), binding.consumer_period)
                selected = (receiver.installation, receiver.version_id, receiver.period)
                if selected != consumer or owner.passport_id not in access.providers(receiver.passport_id):
                    raise SignInRefusedError("unauthorized")
                if not isinstance(value, ReferenceSourcesRequest):
                    return {"internal": True}
                for candidate in value.candidates:
                    use = ReferenceUse(owner.passport_id, value.target.type, candidate.source.type, candidate.relation)
                    if not target_compatible(receiver.references, use, owner.references):
                        raise OrganizationNotFoundError("not_found")
            elif owner != receiver:
                raise SignInRefusedError("unauthorized")
        return {"internal": True}

    @result_instance("accepted", bool, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Bind an original request to the authenticated plugin and the release running this backend")
    @context_requires("user.credential")
    async def direct_aspect(
        self, params: VerifyDelegationParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView,
    ) -> dict[str, bool]:
        if state["internal"]:
            return {"accepted": True}
        token = cast(SecretStr, ctx.get("user.credential"))
        claims = cast(PluginTokensController, connections[PLUGIN_TOKENS_CONNECTION_KEY]).read(token.get_secret_value())
        if not claims or claims.get("purpose") != "original":
            return {"accepted": False}
        root = f"/p/{params.plugin}/api/{params.organization}"
        path = params.scope.partition("?")[0]
        if params.body or path.startswith(root + "/references/v1/") or not (path == root or path.startswith(root + "/")):
            raise SignInRefusedError("unauthorized")
        store = cast(PluginRegistryStorage, connections[REGISTRY])
        async with store.read_period(params.organization, if_missing=SignInRefusedError("unauthorized")) as oid:
            caller = await box.run(
                CheckPluginCallerAction,
                CallerParams(
                    token=token, code=params.organization, organization=oid,
                    write=params.method not in ("GET", "HEAD", "OPTIONS"),
                ),
                connections,
            )
            if caller.origin.name != params.plugin or caller.origin.version_id != params.release:
                raise SignInRefusedError("unauthorized")
        return {"accepted": True}

    @summary_aspect("Verify the proof against the current receiver and exact backend request")
    @context_requires("user.credential")
    async def check_summary(
        self,
        params: VerifyDelegationParams,
        state: BaseState,
        box: ToolsBox,
        connections: Connections,
        ctx: ContextView,
    ) -> AcceptedDelegationResult:
        if state["accepted"]:
            return AcceptedDelegationResult(accepted=True)
        store = cast(PluginRegistryStorage, connections[REGISTRY])
        async with store.read_period(params.organization, if_missing=SignInRefusedError("unauthorized")) as oid:
            await box.run(
                AuthorizeDelegationAction,
                DirectParams(
                    **params.model_dump(exclude={"release"}),
                    recipient=params.release,
                    locked=oid,
                    kind="backend",
                    token=cast(SecretStr, ctx.get("user.credential")),
                    write=params.method not in ("GET", "HEAD", "OPTIONS"),
                ),
                connections,
            )
        return AcceptedDelegationResult(accepted=True)
