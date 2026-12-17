"""Final refusal metadata for the installation operator."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import Field

from aoa.action_machine.model.base_schema import BaseSchema


class RefusalStatusSchema(BaseSchema):
    writer: str = Field(description="Verified originating writer")
    event_id: UUID = Field(description="Rejected event identity")
    refused_at: datetime = Field(description="Time of permanent refusal")
    reason: Literal[
        "invalid_record",
        "invalid_timestamp",
        "unknown_organization",
        "writer_disabled",
        "undeclared_event",
        "invalid_payload",
        "identity_conflict",
    ] = Field(description="Stable refusal code")
