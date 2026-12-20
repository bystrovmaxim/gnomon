"""One consumer decision or the verified result of one operator command."""

from datetime import datetime
from typing import Literal

from pydantic import ConfigDict

from aoa.action_machine.model.base_schema import BaseSchema


class ReferenceInterventionResult(BaseSchema):
    model_config = ConfigDict(frozen=True, extra="forbid")

    outcome: Literal["live", "missing", "cancelled", "scheduled", "refused", "repaired"]
    recorded_at: datetime | None = None
