"""Only the authorized display detail that core may associate with this candidate."""

from uuid import UUID

from pydantic import ConfigDict, Field

from aoa.action_machine.model.base_schema import BaseSchema


class VisibleReferenceSource(BaseSchema):
    model_config = ConfigDict(frozen=True, extra="forbid")

    generation: UUID = Field(description="Current, visible attachment checked by the consumer")
    title: str = Field(min_length=1, max_length=256, description="Authorized display title")
