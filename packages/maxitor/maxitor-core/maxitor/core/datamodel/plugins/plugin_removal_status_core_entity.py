"""An installation's progress at one observation, with no persisted counter."""

from __future__ import annotations

from typing import Self
from uuid import UUID

from maxitor.core.plugins.plugins_domain import PluginsDomain
from pydantic import Field, model_validator

from aoa.action_machine.domain import BaseCoreEntity
from aoa.action_machine.intents.entity import entity


@entity(description="Observed cleanup progress for one installation.", domain=PluginsDomain)
class PluginRemovalStatusCoreEntity(BaseCoreEntity):
    """A complete snapshot can report zero. A missing observation cannot."""

    id: UUID = Field(description="Installation identity for the observation.")
    available: bool = Field(description="Whether all accepted releases were counted in one snapshot.")
    remaining: int | None = Field(ge=0, description="Physical rows left across all releases, or NULL if unknown.")

    @model_validator(mode="after")
    def consistent_count(self) -> Self:
        if self.available != (self.remaining is not None):
            raise ValueError("A complete observation requires a count and an incomplete one cannot report a count.")
        return self
