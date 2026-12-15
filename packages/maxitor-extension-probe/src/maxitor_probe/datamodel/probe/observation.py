"""A version observed by one connected probe."""

from datetime import datetime
from uuid import UUID

from maxitor_probe.probe_domain import ProbeDomain
from pydantic import Field

from aoa.action_machine.domain import BaseCoreEntity
from aoa.action_machine.intents.entity import entity


@entity(description="One observation on entry to each probe binding.", domain=ProbeDomain)
class ObservationCoreEntity(BaseCoreEntity):
    id: UUID = Field(description="Unique identity of this observation.")
    core_version: str = Field(description="Running release reported by the private read.")
    label: str | None = Field(description="Operator label. NULL for observations made before 1.1.")
    created_at: datetime = Field(description="Time the version was observed.")
    updated_at: datetime | None = Field(description="Last change time. NULL until an update.")


Observation = ObservationCoreEntity
