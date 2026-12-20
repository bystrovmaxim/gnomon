"""Use a member bearer for a chosen edit and a fresh backend credential for each settlement."""

import os
import re
from typing import Any, TypeVar
from urllib.parse import urlsplit

import httpx
from pydantic import BaseModel, SecretStr, ValidationError

from aoa.action_machine.intents.meta import meta
from aoa.action_machine.resources.base_gateway import BaseGateway
from maxitor_plugin_sdk.references.actions.apply_reference_step_action import ApplyReferenceStepResult
from maxitor_plugin_sdk.references.actions.open_reference_target_action import OpenReferenceTargetResult
from maxitor_plugin_sdk.references.actions.read_reference_evidence_action import ReadReferenceEvidenceResult
from maxitor_plugin_sdk.references.reference_body import ReferenceBody
from maxitor_plugin_sdk.references.reference_object import ReferenceObject
from maxitor_plugin_sdk.references.reference_panel import ReferencePanel
from maxitor_plugin_sdk.references.reference_provider import ReferenceProvider
from maxitor_plugin_sdk.references.reference_refusal_error import ReferenceRefusalError
from maxitor_plugin_sdk.references.reference_target_request import ReferenceTargetRequest

REFERENCE_GATEWAY = "reference_gateway"
Model = TypeVar("Model", bound=BaseModel)


@meta(description="Original member requests and narrowly scoped service settlements")
class ReferenceGateway(BaseGateway):
    def __init__(
        self, origin: str, audience: str, *, service_key: str | None = None, transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._origin = origin.rstrip("/")
        address = urlsplit(self._origin)
        if address.scheme not in ("http", "https") or not address.hostname or address.username is not None or any(
            (address.path, address.fragment, address.query)
        ):
            raise ValueError("invalid gateway origin")
        self._audience = audience
        self._key = SecretStr(service_key if service_key is not None else os.environ["MAXITOR_PLUGIN_SERVICE_KEY"])
        self._transport = transport

    async def _request(self, path: str, bearer: SecretStr | None, *, body: dict[str, Any] | None = None, params: dict[str, str] | None = None) -> dict[str, Any]:
        headers = {"Authorization": "Bearer " + bearer.get_secret_value()} if bearer else {}
        try:
            async with httpx.AsyncClient(transport=self._transport, trust_env=False, timeout=4) as client:
                reply = await client.request(
                    "POST" if body is not None else "GET", self._origin + path, headers=headers, json=body, params=params
                )
            if reply.status_code == 404:
                raise ReferenceRefusalError("not_found", 404)
            if reply.status_code in (401, 403):
                raise ReferenceRefusalError("access_denied", reply.status_code)
            if reply.status_code == 409:
                raise ReferenceRefusalError("reference_operation_conflict", 409)
            if reply.status_code == 200 and len(reply.content) <= 65536:
                data = reply.json()
                if isinstance(data, dict):
                    return data
        except (httpx.HTTPError, ValueError, RecursionError):
            pass
        raise ReferenceRefusalError("owner_unavailable", 502)

    async def discover(self, organization: str, credential: SecretStr, owner: str | None = None) -> ReferenceProvider:
        if not re.fullmatch("[a-z0-9][a-z0-9-]{0,62}", organization):
            raise ReferenceRefusalError("not_found", 404)
        data = {"organization": organization}
        if owner is not None:
            data["provider_id"] = owner
        answer = await self._request("/api/v1/gateway/reference-provider", credential, body=data)
        try:
            provider = ReferenceProvider.model_validate(answer)
        except ValidationError:
            raise ReferenceRefusalError("owner_unavailable", 502) from None
        if (owner is None) != (provider.owner is None):
            raise ReferenceRefusalError("not_found", 404)
        return provider

    async def require_writable(self, organization: str, credential: SecretStr) -> None:
        result = await self._request("/api/v1/presence/plugin-write", None, body={
            "token": credential.get_secret_value(), "organization": organization, "audience": self._audience,
        })
        if result:
            raise ReferenceRefusalError("access_denied", 403)

    @staticmethod
    def _prefix(organization: str, provider: ReferenceProvider) -> str:
        if not provider.owner or not re.fullmatch("[a-z0-9][a-z0-9-]{0,62}", organization):
            raise ReferenceRefusalError("not_found", 404)
        return f"/p/{provider.owner}/api/{organization}/references/v1/"

    async def resolve(self, organization: str, credential: SecretStr, provider: ReferenceProvider, query: ReferenceTargetRequest) -> ReferenceObject:
        if query.lifetime is not None:
            raise ReferenceRefusalError("not_found", 404)
        result = await self._request(
            self._prefix(organization, provider) + "targets/" + query.type, credential,
            params={"key": query.key, "source": query.source, "relation": query.relation},
        )
        try:
            return ReferenceObject.model_validate(result)
        except ValidationError:
            raise ReferenceRefusalError("owner_unavailable", 502) from None

    async def open_panel(self, organization: str, credential: SecretStr, provider: ReferenceProvider, query: ReferenceTargetRequest) -> ReferencePanel:
        if not query.lifetime:
            raise ReferenceRefusalError("not_found", 404)
        result = await self._request(
            self._prefix(organization, provider) + "targets/" + query.type + "/open", credential,
            params={"key": query.key, "source": query.source, "relation": query.relation, "lifetime": str(query.lifetime)},
        )
        try:
            return OpenReferenceTargetResult.model_validate(result).panel
        except ValidationError:
            raise ReferenceRefusalError("owner_unavailable", 502) from None

    async def reserve(self, organization: str, credential: SecretStr, provider: ReferenceProvider, request: ReferenceBody) -> ApplyReferenceStepResult:
        result = await self._request(
            self._prefix(organization, provider) + "reserve", credential, body=request.model_dump(mode="json")
        )
        try:
            return ApplyReferenceStepResult.model_validate(result)
        except ValidationError:
            raise ReferenceRefusalError("owner_unavailable", 502) from None

    async def _service(self, evidence: ReadReferenceEvidenceResult) -> tuple[str, SecretStr]:
        answer = await self._request("/api/v1/gateway/service-token", None, body={
            "organization": evidence.organization_code, "service_key": self._key.get_secret_value(),
        })
        if not isinstance(answer.get("token"), str) or not answer["token"]:
            raise ReferenceRefusalError("owner_unavailable", 502)
        token = SecretStr(answer["token"])
        provider = await self.discover(evidence.organization_code, token, evidence.owner_passport_id)
        if (
            provider.organization_id != evidence.organization_id
            or provider.consumer_organization_plugin_id != evidence.consumer_organization_plugin_id
            or provider.owner_organization_plugin_id != evidence.owner_organization_plugin_id
        ):
            raise ReferenceRefusalError("not_found", 404)
        return self._prefix(evidence.organization_code, provider), token

    async def settle(self, evidence: ReadReferenceEvidenceResult) -> ApplyReferenceStepResult:
        prefix, token = await self._service(evidence)
        step = {"saved": "confirm", "removed": "release", "cancelled": "cancel"}[evidence.settlement.outcome]
        answer = await self._request(prefix + step, token, body=evidence.settlement.model_dump(mode="json"))
        try:
            return ApplyReferenceStepResult.model_validate(answer)
        except ValidationError:
            raise ReferenceRefusalError("evidence_missing", 502) from None

    async def repair(self, evidence: ReadReferenceEvidenceResult, proof: BaseModel, response_model: type[Model]) -> Model:
        """Deliver a reverified cancellation with the operator's exact reviewed attempt."""
        data = proof.model_dump(mode="json")
        expected = evidence.settlement.model_dump(mode="json")
        if evidence.settlement.outcome != "cancelled" or {key: data.get(key) for key in expected} != expected:
            raise ReferenceRefusalError("evidence_missing", 409)
        prefix, token = await self._service(evidence)
        answer = await self._request(prefix + "repair", token, body=data)
        try:
            return response_model.model_validate(answer)
        except ValidationError:
            raise ReferenceRefusalError("evidence_missing", 502) from None
