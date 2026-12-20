"""The consumer's final outcome for the saved generation or a separate removal."""

from typing import Literal, Self
from uuid import UUID

from pydantic import Field, model_validator

from maxitor_plugin_sdk.references.reference_body import ReferenceBody


class ReferenceSettlement(ReferenceBody):
    originating_operation_id: UUID
    outcome: Literal["saved", "cancelled", "removed"]
    resulting_slot_version: int | None = Field(ge=1, strict=True)

    @model_validator(mode="after")
    def evidence(self) -> Self:
        if (self.outcome == "removed") != (self.operation_id != self.originating_operation_id):
            raise ValueError("only removal uses a new operation")
        if self.originating_operation_id in {self.target.lifetime, self.source.lifetime, self.slot.id, self.generation}:
            raise ValueError("invalid originating operation identity")
        expected = None if self.outcome == "cancelled" else self.slot.version + 1
        if self.resulting_slot_version != expected:
            raise ValueError("slot result differs from the committed outcome")
        return self
