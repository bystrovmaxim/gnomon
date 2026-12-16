"""Capture support verified for a plugin release."""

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


@entity(description="Capture support verified for a plugin release.", domain=PluginsDomain)
class PluginEventCaptureCoreEntity(BaseCoreEntity):
    """Capture support verified for a plugin release."""

    id: UUID = Field(description="Stable record identity.")
    plugin_version: Annotated[AssociationOne[PluginVersionCoreEntity], Inverse(field_name="event_captures")] = Field(
        description="Release in plugin_version that owns this declaration."
    )
    capture_format: int = Field(description="Supported capture protocol version.")
    catalog_digest: str = Field(description="SHA-256 of the verified organization catalog.")
    created_at: datetime = Field(description="Time the row was recorded.")
    updated_at: datetime | None = Field(description="Time of last change. NULL until the first update.")
