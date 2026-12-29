"""Resolve a reference principal only after runner admission and the SDK's independent JWT check."""

from __future__ import annotations

import os
from typing import TYPE_CHECKING, Any

from aoa.action_machine.context import Context
from aoa.action_machine.runtime.base_coordinator import BaseCoordinator
from maxitor_plugin_sdk.installation_authority import InstallationAuthority
from maxitor_plugin_sdk.references.reference_request import ReferenceRequest
from maxitor_plugin_sdk.references.reference_user import ReferenceUser
from maxitor_plugin_sdk.references.verified_reference_scope import INTERNAL, SETTLEMENT, VerifiedReferenceScope
from maxitor_plugin_sdk.roles import CORE_ROLES

if TYPE_CHECKING:
    from aoa.action_machine.auth.jwt_auth.jwt_auth_coordinator import JwtAuthCoordinator


class ReferenceAuthCoordinator(BaseCoordinator):
    """The runner attests to fresh core authorization. No header can set its ASGI state marker."""

    def __init__(self, recipient: str, release: str, tokens: JwtAuthCoordinator):
        self.recipient, self.release, self.tokens = recipient, release, tokens

    @classmethod
    def for_plugin(cls, recipient: str, jwks_url: str) -> ReferenceAuthCoordinator:
        # The offline CLI does not install the token verifier.
        from aoa.action_machine.auth.jwt_auth.jwt_auth_coordinator import JwtAuthCoordinator  # pylint: disable=import-outside-toplevel

        return cls(
            recipient, os.getenv("MAXITOR_REVIEWED_RELEASE", ""),
            JwtAuthCoordinator(
                jwks_url=jwks_url, issuer="maxitor", audience=recipient, algorithm="EdDSA",
                role_registry=CORE_ROLES, session_id_claim="sid",
            ),
        )

    @staticmethod
    def _verify_principal(claims: dict[str, Any], binding: VerifiedReferenceScope) -> None:
        """Only the calling service may settle a reservation. Member reads use a person’s identity."""
        if binding.purpose in SETTLEMENT:
            if (claims["roles"], claims["sub"]) != (["service"], "plugin:" + claims["source"]):
                raise ValueError
        elif claims["roles"] not in (["member"], ["member", "administrator"]) or claims["sub"].startswith(("core:", "plugin:")):
            raise ValueError

    async def process(self, request_data: Any) -> Context | None:
        import jwt  # pylint: disable=import-outside-toplevel

        request = request_data
        verified = request.scope.get("state", {}).get("maxitor_reference_verified") is True
        if not all((self.release, verified, len(request.headers.getlist("authorization")) == 1, "cookie" not in request.headers)):
            return None
        context = await self.tokens.process(request)
        if context is None:
            return None
        try:
            # JwtAuthCoordinator verified this same bearer with the core's public key.
            token = request.headers["authorization"].partition(" ")[2]
            claims = jwt.decode(token, options={"verify_signature": False})
            code = request.path_params["organization"]
            binding = VerifiedReferenceScope.model_validate(claims["reference"])
            internal = binding.purpose in INTERNAL
            consumer = binding.purpose in {"sources", "evidence", "reschedule", "redeliver"}
            recipient = binding.consumer_release_id if consumer else binding.owner_release_id
            installation = InstallationAuthority.from_claims(claims)
            identity = binding.consumer_organization_plugin_id if consumer else binding.owner_organization_plugin_id
            audience = ("maxitor", self.recipient, code, "reference-read" if internal else "delegated")
            if (claims["iss"], claims["aud"], claims["org"], claims["purpose"]) != audience:
                raise ValueError
            principal = (self.release, context.user.user_id, context.user.session_id)
            selection = (installation.release, installation.organization_id, installation.installation_id)
            if (str(recipient), claims["sub"], claims["sid"]) != principal:
                raise ValueError
            if selection != (recipient, binding.organization_id, identity):
                raise ValueError
            # Require two integer JSON timestamps. Booleans can pass isinstance(value, int).
            if {type(claims["iat"]), type(claims["exp"])} != {int} or not 0 < claims["exp"] - claims["iat"] <= 60:
                raise ValueError
            if {"receiver", "journal"} & claims.keys() or internal != ("source" not in claims):
                raise ValueError
            self._verify_principal(claims, binding)
            raw = request.scope["raw_path"].decode("ascii")
            query = request.scope["query_string"].decode("ascii")
            plugin = raw.split("/")[2]
            parsed = ReferenceRequest.parse(
                request.method, raw + ("?" + query if query else ""), await request.body(),
                root=f"/p/{plugin}/api/{code}",
            )
            if (parsed.purpose, parsed.digest) != (binding.purpose, binding.request_digest):
                raise ValueError
            if internal and parsed.inspection_pair(binding.organization_id) != (
                binding.owner_organization_plugin_id, binding.consumer_organization_plugin_id,
            ):
                raise ValueError
        except (ValueError, KeyError, IndexError, TypeError, RecursionError, jwt.PyJWTError):
            return None
        request.state.reference_scope = binding
        request.state.reference_input = parsed.value
        return Context(
            user=ReferenceUser(
                user_id=context.user.user_id, session_id=context.user.session_id, roles=context.user.roles,
                organization=code, installation=installation, reference_scope=binding, reference_input=parsed.value,
            ),
            request=context.request, runtime=context.runtime,
        )
