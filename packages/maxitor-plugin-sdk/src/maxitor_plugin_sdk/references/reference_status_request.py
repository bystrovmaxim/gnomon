"""Look up a single decision made for this consumer generation."""

from typing import Literal, Self
from uuid import UUID

from pydantic import ConfigDict, model_validator

from aoa.action_machine.model.base_schema import BaseSchema


class ReferenceStatusRequest(BaseSchema):
    model_config = ConfigDict(frozen=True, extra="forbid")

    operation_id: UUID
    generation: UUID
    step: Literal["reserve", "confirm", "cancel", "release"]

    @model_validator(mode="after")
    def distinct(self) -> Self:
        if self.operation_id == self.generation:
            raise ValueError("operation and generation must be distinct")
        return self
