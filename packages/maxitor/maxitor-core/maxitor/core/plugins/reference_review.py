"""One reviewed generation, identified independently of the operator's present authorization."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import ConfigDict, Field

from aoa.action_machine.model.base_schema import BaseSchema


class ReferenceReview(BaseSchema):
    model_config = ConfigDict(frozen=True, extra="forbid")

    consumer: str
    operation_id: UUID
    generation: UUID
    attempt_id: UUID
    observed: Literal["reserved"]
    decision: Literal["unknown", "live", "cancelled", "missing"]
    attempted_at: datetime
    review: str = Field(pattern="^[0-9a-f]{64}$")
