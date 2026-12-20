"""The common parser for the exact HTTP bytes at exchange, admission and SDK dispatch."""

import base64
import hashlib
import json
import re
from dataclasses import dataclass
from typing import Any, Self, cast
from urllib.parse import parse_qsl
from uuid import UUID

from maxitor_plugin_sdk.references.reference_body import ReferenceBody
from maxitor_plugin_sdk.references.reference_candidates_request import ReferenceCandidatesRequest
from maxitor_plugin_sdk.references.reference_operator_request import ReferenceOperatorRequest
from maxitor_plugin_sdk.references.reference_repair_proof import ReferenceRepairProof
from maxitor_plugin_sdk.references.reference_settlement import ReferenceSettlement
from maxitor_plugin_sdk.references.reference_sources_request import ReferenceSourcesRequest
from maxitor_plugin_sdk.references.reference_status_request import ReferenceStatusRequest
from maxitor_plugin_sdk.references.reference_target_request import ReferenceTargetRequest
from maxitor_plugin_sdk.references.verified_reference_scope import OPERATOR, ReferencePurpose

MAX_REFERENCE_BYTES = 65536
ReferenceInput = (
    ReferenceRepairProof | ReferenceOperatorRequest | ReferenceSettlement | ReferenceBody | ReferenceTargetRequest | ReferenceStatusRequest
    | ReferenceCandidatesRequest | ReferenceSourcesRequest
)
_OUTCOMES = {"confirm": "saved", "cancel": "cancelled", "release": "removed"}


def _fields(items: list[tuple[str, Any]]) -> dict[str, Any]:
    data = dict(items)
    if len(items) != len(data):
        raise ValueError("duplicate field")
    return data


@dataclass(frozen=True)
class ReferenceRequest:
    """Data normalized exactly once and a digest of the unchanged method, path, query and body."""

    purpose: ReferencePurpose
    value: ReferenceInput
    digest: str

    @classmethod
    def parse(cls, method: str, scope: str, body: bytes, *, root: str) -> Self:
        if len(body) > MAX_REFERENCE_BYTES or len(scope) > 8192 or not scope.isascii() or "#" in scope:
            raise ValueError("invalid request")
        prefix = root + "/references/v1/"
        if not scope.startswith(prefix):
            raise ValueError("invalid route")
        route, separator, query = scope[len(prefix):].partition("?")
        digest = hashlib.sha256(method.encode("ascii") + b"\0" + scope.encode("ascii") + b"\0" + body).hexdigest()
        if method == "GET" and not body:
            if not query or re.search(r"%(?![0-9A-Fa-f]{2})", query):
                raise ValueError("invalid query encoding")
            fields = _fields(parse_qsl(
                query, keep_blank_values=True, strict_parsing=True, encoding="ascii", errors="strict", max_num_fields=4,
            ))
            target = re.fullmatch(r"targets/([a-z][a-z0-9_]{0,30})(/open)?", route)
            if target:
                if ("lifetime" in fields) != bool(target[2]) or "type" in fields:
                    raise ValueError("invalid target query")
                value = ReferenceTargetRequest.model_validate({"type": target[1], **fields})
                return cls("open" if target[2] else "resolve", value, digest)
            status = re.fullmatch(r"operations/([a-f0-9-]{36})/([a-f0-9-]{36})", route)
            if status and set(fields) == {"step"}:
                request = ReferenceStatusRequest(operation_id=UUID(status[1]), generation=UUID(status[2]), step=fields["step"])
                return cls("status", request, digest)
        elif method == "POST" and not separator:
            return cls._post(route, body, digest)
        raise ValueError("unsupported reference request")

    @classmethod
    def _post(cls, route: str, body: bytes, digest: str) -> Self:
        data = json.loads(body.decode("utf-8"), object_pairs_hook=_fields)
        if route == "repair":
            return cls("repair", ReferenceRepairProof.model_validate(data), digest)
        if route in OPERATOR:
            operator = ReferenceOperatorRequest.model_validate(data)
            if operator.action != route:
                raise ValueError("wrong operator action")
            return cls(operator.action, operator, digest)
        if route == "reserve":
            return cls("reserve", ReferenceBody.model_validate(data), digest)
        if route in _OUTCOMES:
            settlement = ReferenceSettlement.model_validate(data)
            if settlement.outcome != _OUTCOMES[route]:
                raise ValueError("wrong settlement outcome")
            return cls(cast(ReferencePurpose, route), settlement, digest)
        if route == "candidates":
            return cls("candidates", ReferenceCandidatesRequest.model_validate(data), digest)
        if route == "sources":
            return cls("sources", ReferenceSourcesRequest.model_validate(data), digest)
        raise ValueError("unsupported reference request")

    def inspection_pair(self, organization: UUID) -> tuple[UUID, UUID | None]:
        """The internal routing identities must agree with the owner's exact locator or consumer batch."""
        if isinstance(self.value, ReferenceOperatorRequest):
            return self.value.owner_organization_plugin_id, self.value.consumer_organization_plugin_id
        if isinstance(self.value, ReferenceCandidatesRequest):
            locator = base64.urlsafe_b64decode(self.value.target_locator)
            if locator[:16] == organization.bytes:
                return UUID(bytes=locator[16:32]), None
        if isinstance(self.value, ReferenceSourcesRequest):
            return self.value.owner_organization_plugin_id, self.value.candidates[0].consumer_organization_plugin_id
        raise ValueError("not an inspection request for this organization")
