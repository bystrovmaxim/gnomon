"""Private browser stand. Drop a real committed reply and delay only automatic cancellation."""

from pathlib import Path

import httpx


class FixtureTransport(httpx.AsyncBaseTransport):
    async def handle_async_request(self, request):
        pause = Path("/tmp/maxitor-reference-pause").is_file()
        if pause and request.url.path.endswith("/references/v1/cancel"):
            return httpx.Response(503)
        async with httpx.AsyncHTTPTransport(trust_env=False) as transport:
            response = await transport.handle_async_request(request)
            await response.aread()
        if pause and request.url.path.endswith("/references/v1/reserve") and response.status_code == 200:
            raise httpx.ReadTimeout("Lost reservation response in the private stand")
        return response
