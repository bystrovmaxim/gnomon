"""Receipt for a completed intervention at the selected owner."""

from datetime import datetime

from aoa.action_machine.model.base_schema import BaseSchema


class ReferenceAudit(BaseSchema):
    operator: str
    recorded_at: datetime
    reason: str
