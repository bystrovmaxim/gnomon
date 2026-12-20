"""An internal visibility query to a single addressed consumer."""

from typing import Self
from uuid import UUID

from pydantic import ConfigDict, Field, model_validator

from aoa.action_machine.model.base_schema import BaseSchema
from maxitor_plugin_sdk.references.reference_candidate import ReferenceCandidate
from maxitor_plugin_sdk.references.reference_object import ReferenceObject


class ReferenceSourcesRequest(BaseSchema):
    model_config = ConfigDict(frozen=True, extra="forbid")

    owner_organization_plugin_id: UUID
    target: ReferenceObject
    candidates: tuple[ReferenceCandidate, ...] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def one_consumer(self) -> Self:
        consumers = {item.consumer_organization_plugin_id for item in self.candidates}
        if len(consumers) != 1 or self.owner_organization_plugin_id in consumers:
            raise ValueError("each request must address a single distinct consumer")
        if len({item.generation for item in self.candidates}) != len(self.candidates):
            raise ValueError("duplicate generation")
        return self
