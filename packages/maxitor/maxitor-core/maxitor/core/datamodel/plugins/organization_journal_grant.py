"""An administrator's approval of one organization journal release."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Annotated
from uuid import UUID

from maxitor.core.plugins.plugins_domain import PluginsDomain
from pydantic import Field

from aoa.action_machine.domain import AssociationOne, BaseCoreEntity, Inverse
from aoa.action_machine.intents.entity import entity

if TYPE_CHECKING:
    from maxitor.core.plugins.entities import OrganizationPluginCoreEntity, PluginVersionCoreEntity


@entity(description="An administrator's approval of one organization journal release.", domain=PluginsDomain)
class OrganizationJournalGrantCoreEntity(BaseCoreEntity):
    """An administrator's approval of one organization journal release."""

    id: UUID = Field(description="Stable record identity.")
    organization_id: UUID = Field(description="Organization of the referenced organization_plugin installation.")
    organization_plugin: Annotated[
        AssociationOne[OrganizationPluginCoreEntity], Inverse(field_name="journal_grants")
    ] = Field(description="Installation from organization_plugin.")
    plugin_version: Annotated[AssociationOne[PluginVersionCoreEntity], Inverse(field_name="journal_grants")] = Field(
        description="Release in plugin_version that owns this declaration."
    )
    approved_by: UUID = Field(description="Administrator in the organization's user table.")
    ended_by: UUID | None = Field(description="Closing user in this organization. NULL while open.")
    wheel_digest: str = Field(description="SHA-256 of the approved wheel.")
    generation: UUID = Field(description="Unique approval generation.")
    started_at: datetime = Field(description="Inclusive start of continuous journal access.")
    ended_at: datetime | None = Field(description="Exclusive end of access. NULL while open.")
    created_at: datetime = Field(description="Time the row was recorded.")
    updated_at: datetime | None = Field(description="Time of last change. NULL until the first update.")
