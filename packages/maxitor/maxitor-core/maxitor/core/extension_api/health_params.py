"""Only counters and known transport conditions can cross the reporting boundary."""

from typing import Literal, Self

from pydantic import AwareDatetime, ConfigDict, Field, model_validator

from aoa.action_machine.model import BaseParams

type Failure = Literal[
    "refused",
    "overloaded",
    "limit",
    "confirmation_timeout",
    "write_failed",
    "request_failed",
    "submission_failed",
    "incomplete_reply",
    "unconfirmed_on_stop",
]


class HealthParams(BaseParams):
    model_config = ConfigDict(extra="forbid", frozen=True)
    pending_bytes: int = Field(strict=True, ge=0, le=8 * 1024 * 1024, description="Unconfirmed canonical bytes")
    oldest_pending_at: AwareDatetime | None = Field(description="First pending instant")
    failures: int = Field(strict=True, ge=0, le=2**63 - 1, description="Write and transport failures")
    limit_refusals: int = Field(strict=True, ge=0, le=2**63 - 1, description="Rate or capacity refusals")
    refusals: int = Field(strict=True, ge=0, le=2**63 - 1, description="Final refused submissions")
    error: Failure | None = Field(description="Safe reporting code")

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if bool(self.pending_bytes) != (self.oldest_pending_at is not None):
            raise ValueError("pending volume and age disagree")
        return self
