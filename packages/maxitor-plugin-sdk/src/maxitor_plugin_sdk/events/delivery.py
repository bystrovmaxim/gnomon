"""Identity and ordering shared by the three delivery inputs."""

from typing import Literal, Self

from pydantic import UUID7, AwareDatetime, BaseModel, ConfigDict, Field, model_validator


class Delivery(BaseModel):
    """One immutable position in a subscriber's organization queue."""

    model_config = ConfigDict(frozen=True, extra="forbid")
    id: UUID7
    writer: str = Field(pattern=r"^(core|[a-z0-9-]+(\.[a-z0-9-]+)+)$")
    event: str = Field(pattern=r"^[A-Za-z_][A-Za-z0-9_]*$")
    channel: Literal["debug", "business", "security", "compliance", "error"]
    level: Literal["info", "warning", "critical"]
    written_at: AwareDatetime
    position: int = Field(strict=True, ge=1, le=2**63 - 1)
    acknowledged_mark: int = Field(strict=True, ge=1, le=2**63 - 1)

    @model_validator(mode="after")
    def ordered(self) -> Self:
        if self.acknowledged_mark > self.position:
            raise ValueError("acknowledged_mark exceeds position")
        return self
