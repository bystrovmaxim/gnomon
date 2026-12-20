"""Verify the browser request or a one-hop delegated card listing."""

import jwt
from pydantic import SecretStr

from aoa.action_machine.context import Context
from aoa.action_machine.runtime.base_coordinator import BaseCoordinator

from .card_member import CardMember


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
        delegated = payload.get("purpose") == "delegated"
        if payload.get("org") != organization or payload.get("purpose") not in ("original", "delegated"):
            return None
        if delegated and (request_data.method != "GET" or not request_data.url.path.endswith("/items") or "reference" in payload):
            return None
        subject = context.user
        return Context(
            user=CardMember(
                user_id=subject.user_id, roles=subject.roles, session_id=subject.session_id,
                organization=organization, credential=SecretStr(bearer), delegated=delegated,
            ),
            request=context.request, runtime=context.runtime,
        )
