"""Verify the worker credential against the active receiver."""

from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID

import jwt

from aoa.action_machine.context import Context
from aoa.action_machine.runtime.base_coordinator import BaseCoordinator
from maxitor_plugin_sdk.events.delivery_user import DeliveryUser
from maxitor_plugin_sdk.events.events_role import EventsRole
from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID


def verify_delivery(
    token: str,
    jwks: dict[str, Any],
    *,
    recipient: str,
    release: str,
    organization: UUID,
    code: str,
    generation: str,
    receiver: str,
    grant: UUID | None = None,
) -> dict[str, Any]:
    """Only a single configured issuer key and an exact recipient scope can authorize delivery."""
    expected = {
        "iss": "maxitor",
        "aud": recipient,
        "sub": "core:events",
        "roles": ["events"],
        "org": code,
        "organization_id": str(organization),
        "release": release,
        "generation": generation,
        "receiver": receiver,
    }
    if recipient == JOURNAL_ID:
        if grant is None:
            raise ValueError("missing active journal approval")
        expected["grant"] = str(grant)
    required = {*expected, "iat", "exp", "sid"}
    try:
        kid = jwt.get_unverified_header(token)["kid"]
        (key,) = [
            k
            for k in jwks["keys"]
            if k["kid"] == kid and k["kty"] == "OKP" and k["crv"] == "Ed25519" and k["alg"] == "EdDSA"
        ]
        claims: dict[str, Any] = jwt.decode(
            token,
            jwt.PyJWK.from_dict(key).key,
            algorithms=["EdDSA"],
            issuer="maxitor",
            audience=recipient,
            options={"strict_aud": True, "require": list(required)},
        )
        if set(claims) != required or any(claims[name] != value for name, value in expected.items()):
            raise ValueError
        if (
            any(not isinstance(claims[k], int) or isinstance(claims[k], bool) for k in ("iat", "exp"))
            or not 0 < claims["exp"] - claims["iat"] <= 60
        ):
            raise ValueError
        UUID(str(claims["sid"]))
        return claims
    except (jwt.PyJWTError, KeyError, TypeError, ValueError, AttributeError):
        raise ValueError("invalid delivery credential") from None


class ReceiverAuthCoordinator(BaseCoordinator):
    """Resolve organization identity from the trusted address mapping before any receipt reads."""

    def __init__(
        self,
        recipient: str,
        release: str,
        generation: str,
        receiver: str,
        keys: Callable[[], Awaitable[dict[str, Any]]],
        resolve: Callable[[str], Awaitable[UUID | None]],
        journal_approval: Callable[[UUID, str], Awaitable[UUID | None]] | None = None,
    ) -> None:
        self.recipient, self.release, self.generation, self.receiver = recipient, release, generation, receiver
        self.keys, self.resolve = keys, resolve
        self.journal_approval = journal_approval

    async def process(self, request_data: Any) -> Context | None:
        scheme, _, token = request_data.headers.get("authorization", "").partition(" ")
        code = getattr(request_data, "path_params", {}).get("organization")
        if scheme.lower() != "bearer" or not token or not isinstance(code, str) or not code:
            return None
        org = await self.resolve(code)
        if org is None:
            return None
        try:
            grant = None
            if self.recipient == JOURNAL_ID and self.journal_approval:
                grant = await self.journal_approval(org, self.release)
            claims = verify_delivery(
                token,
                await self.keys(),
                recipient=self.recipient,
                release=self.release,
                organization=org,
                code=code,
                generation=self.generation,
                receiver=self.receiver,
                grant=grant,
            )
        except ValueError:
            return None
        return Context(
            user=DeliveryUser(
                user_id="core:events",
                session_id=claims["sid"],
                roles=(EventsRole,),
                organization=code,
                organization_id=str(org),
                receiver=self.receiver,
            )
        )
