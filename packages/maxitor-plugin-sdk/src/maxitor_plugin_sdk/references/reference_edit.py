"""Immutable member intent. The operation and exact object lifetimes survive retries."""

import hashlib
import json
from uuid import UUID

from pydantic import ConfigDict, Field

from aoa.action_machine.model.base_schema import BaseSchema
from maxitor_plugin_sdk.references.reference_object import Identifier, ReferenceObject
from maxitor_plugin_sdk.references.reference_slot import ReferenceSlot


class ReferenceEdit(BaseSchema):
    model_config = ConfigDict(frozen=True, extra="forbid")

    operation_id: UUID = Field(description="New identity for this request, reused on retries")
    source: ReferenceObject = Field(description="Exact source being edited")
    relation: Identifier = Field(description="Declared use")
    slot: ReferenceSlot = Field(description="Observed slot and version")

    def fingerprint(self, action: str) -> str:
        data = {"action": action, **self.model_dump(mode="json")}
        return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
