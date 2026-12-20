"""Immutable business identity. Neither transport credentials nor request routing enter a replay."""

import hashlib
import json
from typing import Self
from uuid import UUID

from pydantic import ConfigDict, model_validator

from aoa.action_machine.model.base_schema import BaseSchema
from maxitor_plugin_sdk.references.reference_object import Identifier, ReferenceObject
from maxitor_plugin_sdk.references.reference_slot import ReferenceSlot


class ReferenceBody(BaseSchema):
    model_config = ConfigDict(frozen=True, extra="forbid")

    operation_id: UUID
    generation: UUID
    target: ReferenceObject
    source: ReferenceObject
    relation: Identifier
    slot: ReferenceSlot

    @model_validator(mode="after")
    def distinct(self) -> Self:
        if len({self.operation_id, self.generation, self.target.lifetime, self.source.lifetime, self.slot.id}) != 5:
            raise ValueError("operation, generation, slot and lifetimes must be distinct")
        return self

    def fingerprint(self) -> str:
        """Canonical identity of this business input across credentials and JSON encodings."""
        data = self.model_dump(mode="json")
        return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
