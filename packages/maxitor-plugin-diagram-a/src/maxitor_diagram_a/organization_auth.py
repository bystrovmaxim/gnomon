"""Use the AOA gateway verifier and bind its verified bearer to the requested organization."""

import re
from typing import Any

import jwt

from aoa.action_machine.auth.jwt_auth.jwt_auth_coordinator import JwtAuthCoordinator
from aoa.action_machine.context import Context
from aoa.action_machine.exceptions.authentication_contract_error import AuthenticationContractError
from aoa.action_machine.runtime.base_coordinator import BaseCoordinator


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
        # AOA has authenticated this exact bearer. Only its additional organization claim is needed here.
        token = request_data.headers["authorization"].partition(" ")[2]
        claims = jwt.decode(token, options={"verify_signature": False})
        return context if claims.get("org") == org else None
