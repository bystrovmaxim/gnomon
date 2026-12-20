"""The opaque locator issued with a refusal, never a list supplied by a caller."""

from pydantic import ConfigDict, Field

from aoa.action_machine.model.base_schema import BaseSchema


class ReferenceCandidatesRequest(BaseSchema):
    model_config = ConfigDict(frozen=True, extra="forbid")

    target_locator: str = Field(pattern="^[A-Za-z0-9_-]{64}$")
