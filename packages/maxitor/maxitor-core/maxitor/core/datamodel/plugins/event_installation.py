"""The current period of an installation visible to a scoped event read."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from maxitor.core.datamodel.plugins.organization_journal_grant import OrganizationJournalGrantCoreEntity
from maxitor.core.datamodel.plugins.plugin_version_core_entity import PluginVersionCoreEntity
from maxitor.core.plugins.plugins_domain import PluginsDomain
from pydantic import Field

from aoa.action_machine.domain import AssociationOne, BaseCoreEntity, NoInverse
from aoa.action_machine.intents.entity import entity


@entity(description="A continuous enabled interval of one organization plugin", domain=PluginsDomain)
class EventInstallationCoreEntity(BaseCoreEntity):
    id: UUID = Field(description="Organization installation identity")
    release: Annotated[AssociationOne[PluginVersionCoreEntity], NoInverse()] = Field(description="Exact active version")
    since: datetime = Field(description="Earliest adjacent enabled interval")
    subscriber: bool = Field(description="A direct subscription to the authenticated writer exists")
    optional: bool = Field(default=False, description="A direct optional edge with open coverage needs review")
    required_since: datetime | None = Field(default=None, description="Beginning of the continuous required dependency")
    grant: Annotated[AssociationOne[OrganizationJournalGrantCoreEntity] | None, NoInverse()] = Field(
        default=None, description="Current approved journal release"
    )
