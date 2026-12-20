"""Bounded owner evidence with no private labels or target content."""

from datetime import datetime
from uuid import UUID

from pydantic import ConfigDict

from aoa.action_machine.model.base_schema import BaseSchema


class PendingReference(BaseSchema):
    model_config = ConfigDict(frozen=True, extra="forbid")

    consumer_organization_plugin_id: UUID
    operation_id: UUID
    generation: UUID
    attempted_at: datetime
