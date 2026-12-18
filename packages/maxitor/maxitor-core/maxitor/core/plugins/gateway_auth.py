"""Transport for plugin-only requests. A browser session cannot identify a plugin."""

from typing import Any

from pydantic import SecretStr

from aoa.action_machine.context import Context, UserInfo
from aoa.action_machine.runtime.base_coordinator import BaseCoordinator


class GatewayCaller(UserInfo):
    credential: SecretStr


class GatewayAuthCoordinator(BaseCoordinator):
    async def process(self, request_data: Any) -> Context:
        headers = request_data.headers.getlist("authorization")
        scheme, _, value = (headers[0] if len(headers) == 1 else "").partition(" ")
        return Context(user=GatewayCaller(credential=SecretStr(value if scheme.lower() == "bearer" else "")))


class PrivateGatewayResponses:
    """Transport policy also covers adapter validation errors. All decisions stay in actions."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] != "http" or not scope["path"].startswith("/api/v1/gateway/"):
            await self.app(scope, receive, send)
            return

        async def private(message: Any) -> None:
            if message["type"] == "http.response.start":
                message["headers"].append((b"cache-control", b"private, no-store"))
            await send(message)

        await self.app(scope, receive, private)
