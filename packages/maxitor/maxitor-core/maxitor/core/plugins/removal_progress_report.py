"""One bounded count observation on the private progress channel."""

from uuid import UUID

from pydantic import ConfigDict, Field

from aoa.action_machine.model import BaseSchema


class RemovalProgressReport(BaseSchema):
    model_config = ConfigDict(frozen=True, extra="forbid")

    organization: UUID = Field(description="Organization owning the observation")
    installation: UUID = Field(description="Requested stable installation identity")
    available: bool = Field(default=False, description="A single snapshot covered the entire accepted scope")
    remaining_records: int | None = Field(default=None, ge=0, description="Exact physical records left, if available")
    resumed: bool = Field(default=False, description="Verified installation history contains a worker takeover")
