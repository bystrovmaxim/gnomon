"""Current authorization for a single Event Log request."""

from urllib.parse import urljoin
from uuid import UUID

import httpx
from pydantic import BaseModel, ConfigDict


class JournalApproval(BaseModel):
    """Only the core can associate an active grant with a verified organization and installation."""

    model_config = ConfigDict(frozen=True, extra="forbid")
    organization: UUID
    generation: UUID
    installation: str
    gaps: tuple[str, ...] = ()

    @classmethod
    async def check(cls, jwks_url: str, code: str, token: str) -> "JournalApproval":
        url = urljoin(jwks_url, "/api/v1/plugins/events/journal/check")
        async with httpx.AsyncClient(timeout=3, trust_env=False) as client:
            response = await client.post(url, json={"code": code, "proof": token})
        if response.status_code != 200:
            raise ValueError("No active approval")
        return cls.model_validate(response.json())
