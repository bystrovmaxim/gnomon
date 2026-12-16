"""Protected journal receiver requested by a reviewed release."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Annotated
from uuid import UUID

from maxitor.core.plugins.plugins_domain import PluginsDomain
from pydantic import Field

from aoa.action_machine.domain import AssociationOne, BaseCoreEntity, Inverse
from aoa.action_machine.intents.entity import entity

if TYPE_CHECKING:
    from maxitor.core.plugins.entities import PluginVersionCoreEntity


@entity(description="Protected journal receiver requested by a reviewed release.", domain=PluginsDomain)
class PluginEventJournalCoreEntity(BaseCoreEntity):
    """Protected journal receiver requested by a reviewed release."""

    id: UUID = Field(description="Stable record identity.")
    plugin_version: Annotated[AssociationOne[PluginVersionCoreEntity], Inverse(field_name="event_journals")] = Field(
        description="Release in plugin_version that owns this declaration."
    )
    scope: str = Field(description="Organization journal scope.")
    receiver: str = Field(description="Journal receiver path relative to the plugin API.")
    receiver_schema: str = Field(description="Canonical JSON of the protected receiver action, roles and envelope.")
    created_at: datetime = Field(description="Time the row was recorded.")
    updated_at: datetime | None = Field(description="Time of last change. NULL until the first update.")
