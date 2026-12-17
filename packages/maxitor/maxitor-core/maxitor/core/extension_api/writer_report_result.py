"""Health acknowledgement."""

from pydantic import Field

from aoa.action_machine.model import BaseResult


class WriterReportResult(BaseResult):
    recorded: bool = Field(description="The observation is durable")
