"""An authenticated cancellation with a second, separately authorized operator review."""

from typing import Self
from uuid import UUID

from pydantic import Field, model_validator

from maxitor_plugin_sdk.references.reference_settlement import ReferenceSettlement


class ReferenceRepairProof(ReferenceSettlement):
    actor_id: UUID
    attempt_id: UUID
    reason: str = Field(min_length=1, max_length=256, pattern=r"^[^\x00-\x1f]+$")
    ticket: str = Field(pattern="^[0-9a-f]{64}$")
    expires: int

    @model_validator(mode="after")
    def only_cancelled(self) -> Self:
        if self.outcome != "cancelled" or not self.reason.strip():
            raise ValueError("repair requires the original cancellation and an explicit reason")
        return self
