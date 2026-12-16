"""Process counters available to the installation operator."""

from datetime import datetime

from pydantic import Field

from aoa.action_machine.model.base_schema import BaseSchema


class WriterStatusSchema(BaseSchema):
    writer: str = Field(description="Authenticated sender")
    process: str = Field(description="Core process or plugin release")
    pending_bytes: int = Field(description="Pending canonical bytes")
    oldest_pending_at: datetime | None = Field(description="Earliest pending submission")
    reported_at: datetime = Field(description="Last observation received by the core")
    failures: int = Field(description="Write failures")
    limit_refusals: int = Field(description="Limit refusals")
    refusals: int = Field(description="Final refusals")
    error: str | None = Field(description="Safe active failure category")
    alarms: list[str] = Field(description="Active warnings and stale telemetry")
