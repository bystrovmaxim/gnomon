"""The runner supplies the trusted origin. A request supplies the member credential."""

from typing import ClassVar
from urllib.parse import urlsplit

import httpx
from maxitor_plugin_sdk.availability import Availability, AvailabilityError, GatewayClient
from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError

from aoa.action_machine.intents.meta import meta
from aoa.action_machine.resources import BaseController


class Item(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore")
    key: str = Field(min_length=1)
    title: str = Field(min_length=1, max_length=200)


class ItemPage(BaseModel):
    model_config = ConfigDict(frozen=True)
    entries: tuple[Item, ...]
    next: str | None


class ItemUnavailableError(Exception):
    status: ClassVar[int] = 404


class ProviderUnavailableError(ItemUnavailableError):
    status = 502


@meta(description="Read Notes through the caller's authenticated Maxitor gateway")
class ProviderGatewayController(BaseController):
    def __init__(self, origin: str, *, transport: httpx.AsyncBaseTransport | None = None):
        self._origin = origin.rstrip("/")
        address = urlsplit(self._origin)
        if address.scheme not in ("http", "https") or not address.hostname or address.username is not None or any(
            (address.path, address.fragment, address.query)
        ):
            raise ValueError("Invalid gateway origin")
        self._transport = transport

    @classmethod
    def get_wrapper_class(cls) -> None:
        return None

    async def availability(self, organization: str, credential: SecretStr) -> Availability:
        client = GatewayClient(organization, credential.get_secret_value(), transport=self._transport)
        try:
            return await client.availability("io.github.bystrovmaxim.notes")
        except AvailabilityError as error:
            if error.retryable:
                raise ProviderUnavailableError from None
            raise ItemUnavailableError from None

    async def items(self, organization: str, credential: SecretStr, after: str | None, at: str | None) -> ItemPage:
        query: dict[str, str | int] = {"limit": 200}
        if at:
            query["at"] = at
        if after:
            query["after"] = after
        try:
            async with httpx.AsyncClient(transport=self._transport, trust_env=False, timeout=5) as client:
                reply = await client.get(
                    f"{self._origin}/p/notes/api/{organization}/lists/list_items",
                    headers={"Authorization": "Bearer " + credential.get_secret_value()},
                    params=query,
                )
            if reply.status_code in (401, 403, 404):
                raise ItemUnavailableError
            if reply.status_code != 200:
                raise ProviderUnavailableError
            return ItemPage.model_validate_json(reply.content)
        except (httpx.HTTPError, ValidationError):
            raise ProviderUnavailableError from None
