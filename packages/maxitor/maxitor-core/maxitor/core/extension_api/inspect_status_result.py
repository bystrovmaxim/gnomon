"""The status projection cannot include a delivery body."""

from maxitor.core.extension_api.queue_status_schema import QueueStatusSchema
from maxitor.core.extension_api.refusal_status_schema import RefusalStatusSchema
from maxitor.core.extension_api.resolution_status_schema import ResolutionStatusSchema
from maxitor.core.extension_api.writer_status_schema import WriterStatusSchema
from pydantic import Field

from aoa.action_machine.model import BaseResult


class InspectStatusResult(BaseResult):
    queues: list[QueueStatusSchema] = Field(description="Nonempty subscriber queues")
    resolutions: list[ResolutionStatusSchema] = Field(
        default_factory=list, description="Retained outcomes by source, including drained queues"
    )
    refusals: list[RefusalStatusSchema] = Field(
        default_factory=list, description="Recent final refusals without content"
    )
    writers: list[WriterStatusSchema] = Field(description="Process signals for operators")
    thresholds: dict[str, int] = Field(description="Configured inclusive alarm thresholds")
