"""Retained terminal positions for one source within a subscriber queue."""

from uuid import UUID

from pydantic import Field

from aoa.action_machine.model.base_schema import BaseSchema


class ResolutionStatusSchema(BaseSchema):
    organization: UUID = Field(description="Organization owning this queue")
    subscriber: str = Field(description="Subscriber passport identity")
    writer: str = Field(description="Verified event source")
    delivered: int = Field(ge=0, description="Positions with confirmed receipts")
    skipped: int = Field(ge=0, description="Positions explicitly skipped by an administrator")
    revoked: int = Field(ge=0, description="Positions closed after confirmed loss of optional access")
    ineligible: int = Field(ge=0, description="Positions closed at installation or journal end")
