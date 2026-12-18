"""An availability check is a hint. The gateway authorizes every subsequent request."""

import os
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx


@dataclass(frozen=True)
class Availability:
    available: bool
    attachments: dict[str, bool]


class AvailabilityError(Exception):
    """Authenticate again on 401. Only retry temporary failures."""

    def __init__(self, status: int):
        self.status = status
        self.retryable = status >= 500 or status in (408, 429)
        super().__init__(f"Availability check failed ({status})")


class GatewayClient:
    """Bind one backend request's organization and original bearer to the runner's gateway."""

    def __init__(self, organization: str, bearer: str, *, transport: httpx.AsyncBaseTransport | None = None):
        self._organization = organization
        self._bearer = bearer
        self._transport = transport

    async def availability(self, provider_id: str) -> Availability:
        origin = os.environ.get("MAXITOR_GATEWAY_URL", "").rstrip("/")
        address = urlsplit(origin)
        if (
            address.scheme not in ("http", "https")
            or not address.hostname
            or address.username is not None
            or any((address.path, address.query, address.fragment))
        ):
            raise AvailabilityError(502)
        try:
            async with httpx.AsyncClient(trust_env=False, timeout=3, transport=self._transport) as client:
                response = await client.post(
                    origin + "/api/v1/gateway/availability",
                    headers={"Authorization": "Bearer " + self._bearer},
                    json={"organization": self._organization, "provider_id": provider_id},
                )
            if response.status_code != 200:
                raise AvailabilityError(response.status_code)
            data = response.json()
        except (httpx.HTTPError, ValueError) as error:
            raise AvailabilityError(502) from error
        if (
            not isinstance(data, dict)
            or set(data) != {"available", "attachments"}
            or not isinstance(data["available"], bool)
            or not isinstance(data["attachments"], dict)
            or not all(isinstance(x, bool) for x in data["attachments"].values())
        ):
            raise AvailabilityError(502)
        return Availability(data["available"], data["attachments"])
