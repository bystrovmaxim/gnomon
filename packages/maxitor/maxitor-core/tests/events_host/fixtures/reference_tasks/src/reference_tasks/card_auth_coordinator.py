"""Verify the browser, the host's Follow probe or a one-hop delegated card listing."""

import jwt
from maxitor_plugin_sdk.installation_authority import InstallationAuthority
from pydantic import SecretStr

from aoa.action_machine.context import Context
from aoa.action_machine.runtime.base_coordinator import BaseCoordinator

from .card_member import CardMember
from .passport import PREFIX


class CardAuthCoordinator(BaseCoordinator):
    def __init__(self, tokens):
        self._tokens = tokens

    async def process(self, request_data):
        context = await self._tokens.process(request_data)
        if context is None:
            return None
        organization = request_data.path_params.get("organization")
        bearer = request_data.headers["authorization"].partition(" ")[2]
        # Only inspect the same bearer verified by the standard coordinator.
        payload = jwt.decode(bearer, options={"verify_signature": False})
        purpose = payload.get("purpose")
        delegated = purpose == "delegated"
        if payload.get("org") != organization or purpose not in ("original", "delegated", "host"):
            return None
        if purpose == "host" and (
            request_data.method != "GET" or request_data.url.path != PREFIX.format(organization=organization) + "/follow-contract"
        ):
            return None
        if delegated and (request_data.method != "GET" or not request_data.url.path.endswith("/items") or "reference" in payload):
            return None
        try:
            installation = None if purpose == "host" else InstallationAuthority.from_claims(payload)
        except ValueError:
            return None
        subject = context.user
        return Context(
            user=CardMember(
                user_id=subject.user_id, roles=subject.roles, session_id=subject.session_id,
                organization=organization, installation=installation, credential=SecretStr(bearer), delegated=delegated,
            ),
            request=context.request, runtime=context.runtime,
        )
