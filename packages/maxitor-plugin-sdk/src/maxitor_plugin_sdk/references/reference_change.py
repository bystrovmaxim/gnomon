"""Durable consumer outcome returned independently of settlement latency."""

from typing import Literal
from uuid import UUID

from pydantic import ConfigDict, Field

from aoa.action_machine.model.base_schema import BaseSchema


class ReferenceChange(BaseSchema):
    model_config = ConfigDict(frozen=True, extra="forbid")

    operation_id: UUID = Field(description="Identity for reading an uncertain outcome")
    outcome: Literal["saved", "pending", "cancelled"] = Field(description="Durable consumer decision or unknown commit")
    generation: UUID | None = Field(description="One affected generation or absent for a source deletion")
    slot_version: int | None = Field(description="Committed version on a saved single-slot change")
