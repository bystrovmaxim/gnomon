"""Bind a signed reader to the live organization approval before every journal read."""

import os
from typing import Any

import httpx
import jwt
from maxitor_plugin_sdk.events.journal_approval import JournalApproval
from maxitor_plugin_sdk.roles import AdministratorRole

from aoa.action_machine.auth.jwt_auth.jwt_auth_coordinator import JwtAuthCoordinator
from aoa.action_machine.context import Context
from aoa.action_machine.runtime.base_coordinator import BaseCoordinator
from maxitor_event_log.journal_user import JournalUser


class JournalAuthCoordinator(BaseCoordinator):
    def __init__(self, tokens: JwtAuthCoordinator, keys: str) -> None:
        self._tokens = tokens
        self._keys = keys
        self._release = os.getenv("MAXITOR_PLUGIN_RELEASE", "")

    async def process(self, request_data: Any) -> Context | None:
        code = request_data.path_params.get("organization")
        if not code or not self._release:
            return None
        verified = await self._tokens.process(request_data)
        if not verified or AdministratorRole not in verified.user.roles:
            return None
        token = request_data.headers.get("authorization", "").partition(" ")[2]
        # AOA has checked the signature, issuer, audience and lifetime of this exact bearer.
        claims = jwt.decode(token, options={"verify_signature": False})
        if claims.get("org") != code or not claims.get("journal"):
            return None
        try:
            approval = await JournalApproval.check(self._keys, code, token)
        except (ValueError, httpx.HTTPError):
            return None
        if claims["journal"] != {
            "grant": str(approval.generation),
            "organization": str(approval.organization),
            "installation": approval.installation,
            "release": self._release,
        }:
            return None
        user = JournalUser(
            user_id=verified.user.user_id,
            roles=verified.user.roles,
            session_id=verified.user.session_id,
            organization_id=str(approval.organization),
            grant=str(approval.generation),
            gaps=approval.gaps,
        )
        return Context(user=user, request=verified.request, runtime=verified.runtime)
