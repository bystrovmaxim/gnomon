"""Check the tab's current write mode at the core immediately before a user mutation."""

from urllib.parse import urljoin

import httpx


class FollowGuard:
    """Use the same trusted core origin as the plugin's JWKS endpoint. Never forward the browser cookie."""

    def __init__(self, jwks_url: str, audience: str) -> None:
        self.endpoint = urljoin(jwks_url, "/api/v1/presence/plugin-write")
        self.audience = audience

    async def refusal(self, bearer: str, organization: str) -> str | None:
        try:
            async with httpx.AsyncClient(timeout=4, trust_env=False) as client:
                response = await client.post(
                    self.endpoint,
                    json={
                        "token": bearer,
                        "organization": organization,
                        "audience": self.audience,
                    },
                )
            if response.status_code == 200 and response.json() == {}:
                return None
            if response.status_code == 403 and response.json() == {"error": "following_read_only"}:
                return "following_read_only"
        except (httpx.HTTPError, ValueError):
            pass
        return "tab_write_refused"
