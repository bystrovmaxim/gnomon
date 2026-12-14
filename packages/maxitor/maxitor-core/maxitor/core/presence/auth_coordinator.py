"""The outer frame must present its real public Origin before using presence."""

from contextvars import ContextVar
from typing import Any
from urllib.parse import urlsplit

from maxitor.core.auth_coordinator import CoreAuthCoordinator
from maxitor.core.errors import NotAllowedError
from maxitor.core.tokens import SESSION_COOKIE, SessionTokensController

from aoa.action_machine.context.context import Context


class PresenceAuthCoordinator(CoreAuthCoordinator):
    """Require exactly one trusted Origin in addition to the ordinary core session."""

    def __init__(self, secret: str, public_url: str) -> None:
        super().__init__(secret)
        url = urlsplit(public_url)
        self._origin = f"{url.scheme}://{url.netloc}"

    async def process(self, request_data: Any) -> Context:
        """Read Origin from the transport, independently of the action parameters."""
        if request_data.headers.getlist("origin") != [self._origin]:
            raise NotAllowedError("untrusted_origin")
        return await super().process(request_data)


# One adapter task serves the lifetime of a socket. Only the verified transport
# coordinator sets this deadline, before its open action reserves a channel.
socket_expiration: ContextVar[int] = ContextVar("presence_session_expiration", default=0)


class PresenceSocketAuthCoordinator:
    """The adapter closes an unauthenticated upgrade before it dispatches any actions."""

    def __init__(self, secret: str, public_url: str) -> None:
        self._auth = PresenceAuthCoordinator(secret, public_url)
        self._tokens = SessionTokensController(secret)

    async def process(self, request_data: Any) -> Context | None:
        if request_data.query_params:
            return None
        claims = self._tokens.read_session(request_data.cookies.get(SESSION_COOKIE, ""))
        if not claims:
            return None
        try:
            context = await self._auth.process(request_data)
        except NotAllowedError:
            return None
        if not context.user.user_id or not context.user.session_id:
            return None
        socket_expiration.set(int(claims["exp"]))
        return context
