"""The core's limited view of the calling deployment in one organization."""

from uuid import UUID

from pydantic import AwareDatetime, Field

from aoa.action_machine.domain import BaseCoreEntity
from aoa.action_machine.intents.entity import entity
from maxitor_plugin_sdk.installation_writes_domain import InstallationWritesDomain


@entity(description="Current organization installation visible to this deployment", domain=InstallationWritesDomain)
class InstallationSelectionCoreEntity(BaseCoreEntity):
    organization_id: UUID = Field(description="Organization of the scoped deployment read")
    id: UUID = Field(description="Current organization installation")
    release_id: UUID = Field(description="Release selected for this deployment login")
    state: str = Field(description="Current installation state")
    enabled_since: AwareDatetime = Field(description="Beginning of the uninterrupted enabled period")
