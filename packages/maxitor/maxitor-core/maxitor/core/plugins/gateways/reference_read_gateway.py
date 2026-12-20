"""Bounded internal reads from a selected backend. Addresses come exclusively from the registry."""

from __future__ import annotations

import asyncio

import httpx

from aoa.action_machine.intents.meta import meta
from aoa.action_machine.resources import BaseGateway

REFERENCE_READ = "reference_read"


@meta(description="Read current target candidates or permitted source labels from the selected backend")
class ReferenceReadGateway(BaseGateway):
    async def query(self, address: str, path: str, token: str, body: bytes) -> bytes | None:
        """An unavailable, oversized or refused answer never supplies evidence of visibility."""
        if len(body) > 65536:
            return None
        headers = {"authorization": "Bearer " + token, "content-type": "application/json", "accept-encoding": "identity"}
        try:
            async with (
                asyncio.timeout(3),
                httpx.AsyncClient(trust_env=False, follow_redirects=False) as client,
                client.stream("POST", address.rstrip("/") + path, content=body, headers=headers) as response,
            ):
                if response.status_code != 200:
                    return None
                output = bytearray()
                async for chunk in response.aiter_raw():
                    if len(output) + len(chunk) > 131072:
                        return None
                    output.extend(chunk)
                return bytes(output)
        except (TimeoutError, httpx.HTTPError):
            return None
