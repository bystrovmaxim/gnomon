"""The safe, immutable portion of a verified deployment returned to the core."""

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class VerifiedRemovalRelease(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    release: UUID = Field(description="Exact reviewed release")
    wheel_digest: str = Field(pattern=r"^[a-f0-9]{64}$", description="Digest of the reviewed package")
    layout_digest: str = Field(pattern=r"^[a-f0-9]{64}$", description="Fingerprint of the checked storage layout")
    managed: bool = Field(description="Whether the release declares Maxitor-managed storage")
