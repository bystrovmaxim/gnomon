"""One reviewed release covered by a single installation's removal."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Annotated
from uuid import UUID

from maxitor.core.plugins.plugins_domain import PluginsDomain
from pydantic import Field

from aoa.action_machine.domain import AssociationOne, BaseCoreEntity, Inverse
from aoa.action_machine.intents.entity import entity

if TYPE_CHECKING:
    from maxitor.core.datamodel.plugins.organization_plugin_core_entity import OrganizationPluginCoreEntity
    from maxitor.core.datamodel.plugins.plugin_version_core_entity import PluginVersionCoreEntity


@entity(description="A verified release included at removal acceptance.", domain=PluginsDomain)
class PluginRemovalScopeCoreEntity(BaseCoreEntity):
    """The installation and release remain identifiable after the last business row disappears."""

    id: UUID = Field(description="Stable record identity.")
    organization_id: UUID = Field(description="Organization component of the installation key.")
    installation: Annotated[
        AssociationOne[OrganizationPluginCoreEntity], Inverse(field_name="removal_scopes")
    ] = Field(description="Installation whose removal was accepted.")
    plugin_version: Annotated[
        AssociationOne[PluginVersionCoreEntity], Inverse(field_name="removal_scopes")
    ] = Field(description="Distinct release used by this installation.")
    wheel_digest: str = Field(description="Digest of the reviewed wheel.")
    layout_digest: str = Field(description="Digest of the verified physical storage layout.")
    created_at: datetime = Field(description="Time the row was recorded.")
    updated_at: datetime | None = Field(description="Time of last change. NULL until the first update.")
