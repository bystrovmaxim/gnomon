"""Transport for a plugin backend through the actual core exchange and recipient guard."""

import base64
from urllib.parse import urlsplit

import httpx


class ReferenceProxy(httpx.AsyncBaseTransport):
    def __init__(self, case):
        self.case = case
        self.calls = []

    async def handle_async_request(self, request):
        path = request.url.path
        raw = request.url.raw_path.decode("ascii")
        self.calls.append((request.method, raw))
        headers = {"authorization": request.headers.get("authorization", ""), "content-type": "application/json"}
        if path in {"/api/v1/gateway/service-token", "/api/v1/gateway/reference-provider", "/api/v1/presence/plugin-write"}:
            return await self.case.client.request(request.method, self.case.origin + raw, headers=headers, content=request.content)
        _, prefix, name, api, organization, *_ = path.split("/")
        assert prefix == "p" and api == "api" and organization == self.case.code
        bearer = headers["authorization"].removeprefix("Bearer ")
        value = dict(
            token=bearer, organization=organization, plugin=name, kind="backend", method=request.method, scope=raw,
            write=request.method not in ("GET", "HEAD", "OPTIONS"),
        )
        if "/references/v1/" in path:
            value["body"] = base64.b64encode(request.content).decode()
        exchange = await self.case.client.post(self.case.origin + "/api/v1/gateway/exchange", json=value)
        if not exchange.is_success:
            return exchange
        ticket = exchange.json()
        address = ticket["address"]
        assert urlsplit(address).hostname == "127.0.0.1" and address == self.case.addresses[name]
        headers["authorization"] = "Bearer " + ticket["token"]
        return await self.case.client.request(request.method, address + raw, headers=headers, content=request.content)
