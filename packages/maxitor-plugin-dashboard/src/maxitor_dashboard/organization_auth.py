"""Use the AOA gateway verifier and bind its verified bearer to the requested organization."""

import re
from typing import Any

import jwt
from pydantic import Field, SecretStr

from aoa.action_machine.auth.jwt_auth.jwt_auth_coordinator import JwtAuthCoordinator
from aoa.action_machine.context import Context, UserInfo
from aoa.action_machine.exceptions.authentication_contract_error import AuthenticationContractError
from aoa.action_machine.runtime.base_coordinator import BaseCoordinator


class DashboardMember(UserInfo):
    organization: str
    credential: SecretStr = Field(repr=False, exclude=True)


class OrganizationAuthCoordinator(BaseCoordinator):
    def __init__(self, tokens: JwtAuthCoordinator) -> None:
        self.tokens = tokens

    async def process(self, request_data: Any) -> Context | None:
        org = request_data.path_params.get("organization")
        if not isinstance(org, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", org):
            return None
        try:
            context = await self.tokens.process(request_data)
        except (AuthenticationContractError, TypeError):
            return None
        if context is None:
            return None
        # AOA has authenticated this exact bearer. Bind the route and accept only a first-party caller.
        token = request_data.headers["authorization"].partition(" ")[2]
        claims = jwt.decode(token, options={"verify_signature": False})
        if claims.get("org") != org or claims.get("purpose") != "original" or context.user is None:
            return None
        user = context.user
        member = DashboardMember(
            user_id=user.user_id, session_id=user.session_id, roles=user.roles, organization=org, credential=SecretStr(token)
        )
        return Context(user=member, request=context.request, runtime=context.runtime)
