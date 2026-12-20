"""Exact pair and reviewed request, received only over the runner's internal delegation path."""

from typing import Literal, Self
from uuid import UUID

from pydantic import ConfigDict, Field, model_validator

from aoa.action_machine.model.base_schema import BaseSchema


class ReferenceOperatorRequest(BaseSchema):
    model_config = ConfigDict(frozen=True, extra="forbid")

    owner_organization_plugin_id: UUID
    consumer_organization_plugin_id: UUID | None = None
    action: Literal["pending", "evidence", "reschedule", "redeliver"]
    operation_id: UUID | None = None
    generation: UUID | None = None
    actor_id: UUID | None = None
    attempt_id: UUID | None = None
    reason: str | None = Field(default=None, min_length=1, max_length=256, pattern=r"^[^\x00-\x1f]+$")
    ticket: str | None = Field(default=None, pattern="^[0-9a-f]{64}$")
    expires: int | None = None

    @model_validator(mode="after")
    def exact(self) -> Self:
        for value in (self.operation_id, self.generation, self.consumer_organization_plugin_id):
            if (value is None) != (self.action == "pending"):
                raise ValueError("missing or unexpected installation or generation")
        for item in (self.actor_id, self.attempt_id, self.reason, self.ticket, self.expires):
            if (item is None) != (self.action != "redeliver"):
                raise ValueError("invalid intervention")
        if self.reason and not self.reason.strip():
            raise ValueError("reason is blank")
        return self
