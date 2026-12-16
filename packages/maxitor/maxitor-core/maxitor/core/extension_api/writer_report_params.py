"""The verified identity is attached by the core after authentication."""

from maxitor.core.extension_api.health_params import HealthParams
from pydantic import Field


class WriterReportParams(HealthParams):
    writer: str = Field(description="Verified writer passport")
    process: str = Field(description="Bound process or release")
