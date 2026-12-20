"""Read public labels from the selected direct dependency without persisting object contents."""

from uuid import UUID

import httpx
from maxitor_plugin_sdk.references import ReferenceProvider, ReferenceRefusalError
from pydantic import SecretStr

from aoa.action_machine.intents.meta import meta
from aoa.action_machine.resources.base_gateway import BaseGateway

from .choice import Choice


@meta(description="Authorized fixture selections for the current member")
class ChoiceGateway(BaseGateway):
    def __init__(self, origin, key, transport):
        self._origin, self._key, self._transport = origin, SecretStr(key), transport

    async def delegated_installation(self, code: str) -> ReferenceProvider:
        """Resolve only this recipient's organization without forwarding a delegated bearer."""
        async with httpx.AsyncClient(base_url=self._origin, transport=self._transport, trust_env=False, timeout=4) as client:
            response = await client.post("/api/v1/gateway/service-token", json={
                "organization": code, "service_key": self._key.get_secret_value(),
            })
            if response.status_code != 200:
                raise ReferenceRefusalError("not_found", 404)
            response = await client.post("/api/v1/gateway/reference-provider", json={"organization": code}, headers={
                "Authorization": "Bearer " + response.json()["token"],
            })
            if response.status_code != 200:
                raise ReferenceRefusalError("not_found", 404)
            return ReferenceProvider.model_validate(response.json())

    async def labels(self, code: str, token: SecretStr, provider: ReferenceProvider, target: str) -> tuple[Choice, ...]:
        headers = {"Authorization": "Bearer " + token.get_secret_value()}
        prefix = f"/p/{provider.owner}/api/{code}"
        try:
            async with httpx.AsyncClient(base_url=self._origin, transport=self._transport, trust_env=False, timeout=4) as client:
                if target == "task":
                    response = await client.get(prefix + "/items", headers=headers)
                    if response.status_code != 200:
                        raise ReferenceRefusalError("not_found", 404)
                    return tuple(Choice(
                        key=row["source"]["key"], title=row["title"], author=row["author"],
                    ) for row in response.json()["items"])
                response = await client.get(prefix + "/lists/list_items", headers=headers, params={"limit": 200})
                if response.status_code != 200:
                    raise ReferenceRefusalError("not_found", 404)
                choices = []
                for item in response.json()["entries"]:
                    item_id = UUID(item["key"])
                    notes = await client.get(prefix + f"/items/{item_id}/published", headers=headers)
                    if notes.status_code == 200:
                        for note in notes.json()["notes"]:
                            choices.append(Choice(key=note["id"], title=item["title"], author=note["writer_name"]))
                return tuple(choices)
        except (httpx.HTTPError, KeyError, ValueError, TypeError):
            raise ReferenceRefusalError("owner_unavailable", 502) from None
