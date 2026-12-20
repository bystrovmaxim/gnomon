"""One owner-reported protection to check against the consumer's current attachment."""

from typing import Self
from uuid import UUID

from pydantic import ConfigDict, model_validator

from aoa.action_machine.model.base_schema import BaseSchema
from maxitor_plugin_sdk.references.reference_object import Identifier, ObjectKey, ReferenceObject


class ReferenceCandidate(BaseSchema):
    model_config = ConfigDict(frozen=True, extra="forbid")

    consumer_organization_plugin_id: UUID
    source: ReferenceObject
    relation: Identifier
    slot_id: UUID
    slot_key: ObjectKey
    generation: UUID

    @model_validator(mode="after")
    def distinct(self) -> Self:
        if len({self.slot_id, self.source.lifetime, self.generation}) != 3:
            raise ValueError("slot, source lifetime and generation must be distinct")
        return self
