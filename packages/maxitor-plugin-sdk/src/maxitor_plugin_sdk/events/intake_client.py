"""The service token and submission URL belong to the process, never to a submitted event."""

import asyncio
from time import monotonic
from typing import Self

import httpx

from maxitor_plugin_sdk.events.projection import Document


class IntakeClient:
    """One credential cache per writer release. Refresh on expiry and on authentication failure."""

    def __init__(self, base_url: str, service_key: str, *, transport: httpx.AsyncBaseTransport | None = None) -> None:
        url = httpx.URL(base_url)
        if url.scheme not in {"http", "https"} or not url.host or url.userinfo or not service_key:
            raise ValueError("invalid event service configuration")
        self._http = httpx.AsyncClient(base_url=url, transport=transport, timeout=10, trust_env=False)
        self._key = service_key
        self._lock = asyncio.Lock()
        self._token = ""
        self._until = 0.0

    async def __aenter__(self) -> Self:
        await self._http.__aenter__()
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self._http.aclose()

    async def _credential(self) -> str:
        async with self._lock:
            now = monotonic()
            if not self._token or now >= self._until:
                reply = await self._http.post("/api/v1/gateway/service-token", json={"service_key": self._key, "aud": "maxitor"})
                reply.raise_for_status()
                body = reply.json()
                token = body.get("token") if isinstance(body, dict) else None
                if not isinstance(token, str) or not token or not token.isascii() or not token.isprintable():
                    raise ValueError("missing writer credential")
                self._token, self._until = token, now + 45
            return self._token

    async def _post(self, path: str, data: Document) -> httpx.Response:
        token = await self._credential()
        reply = await self._http.post(path, json=data, headers={"Authorization": f"Bearer {token}"})
        if reply.status_code in (401, 403) and token == self._token:
            self._token = ""
        return reply

    async def delivery(self, generation: str, target: Document | None = None) -> httpx.Response:
        return await self._post("/api/v1/events/delivery-token", {"generation":generation,"target":target})

    async def health(self, sample: Document) -> httpx.Response:
        return await self._post("/api/v1/events/health", sample)

    async def submit(self, records: list[Document]) -> httpx.Response:
        return await self._post("/api/v1/events/accept", {"records": records})
