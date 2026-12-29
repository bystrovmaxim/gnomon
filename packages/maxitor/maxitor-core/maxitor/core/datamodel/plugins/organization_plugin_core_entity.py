"""The installation and its lifecycle in one organization."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Annotated

from maxitor.core.datamodel.plugins.organization_journal_grant import OrganizationJournalGrantCoreEntity
from maxitor.core.plugins.plugins_domain import PluginsDomain
from pydantic import Field

from aoa.action_machine.domain import (
    AssociationMany,
    AssociationOne,
    BaseCoreEntity,
    BaseStateEntity,
    CompositeMany,
    Inverse,
    Lifecycle,
    NoInverse,
    value,
)
from aoa.action_machine.intents.entity import entity

if TYPE_CHECKING:
    from maxitor.core.datamodel.plugins.plugin_event_period_core_entity import PluginEventPeriodCoreEntity
    from maxitor.core.datamodel.plugins.plugin_removal_scope_core_entity import PluginRemovalScopeCoreEntity
    from maxitor.core.entities import AccountCoreEntity


class OrganizationPluginStateEntity(BaseStateEntity):
    """A plugin in one organization: installing, enabled, disabled, failed, removing or removed."""

    sort_order: int = Field(default=0, description="Display order of the states")

    INSTALLING = value(code="installing", display_name="Installing", sort_order=1)
    ENABLED = value(code="enabled", display_name="Enabled", sort_order=2)
    DISABLED = value(code="disabled", display_name="Disabled", sort_order=3)
    FAILED = value(code="failed", display_name="Failed", sort_order=4)
    REMOVING = value(code="removing", display_name="Removing", sort_order=5)
    REMOVED = value(code="removed", display_name="Removed", sort_order=6)


class OrganizationPluginLifecycle(Lifecycle[OrganizationPluginStateEntity]):
    """
    Installing ends enabled or failed; a failed install is retried or dropped; enabled and disabled go to each other;
    removing (bystrovmaxim/gnomon#94) takes enabled or disabled to removed, which is final.
    """

    _template = (
        Lifecycle()
        .state(OrganizationPluginStateEntity.INSTALLING)
        .to(OrganizationPluginStateEntity.ENABLED, OrganizationPluginStateEntity.FAILED)
        .initial()
        .state(OrganizationPluginStateEntity.ENABLED)
        .to(OrganizationPluginStateEntity.DISABLED, OrganizationPluginStateEntity.REMOVING)
        .intermediate()
        .state(OrganizationPluginStateEntity.DISABLED)
        .to(OrganizationPluginStateEntity.ENABLED, OrganizationPluginStateEntity.REMOVING)
        .intermediate()
        .state(OrganizationPluginStateEntity.FAILED)
        .to(OrganizationPluginStateEntity.INSTALLING, OrganizationPluginStateEntity.REMOVED)
        .intermediate()
        .state(OrganizationPluginStateEntity.REMOVING)
        .to(OrganizationPluginStateEntity.REMOVED)
        .intermediate()
        .state(OrganizationPluginStateEntity.REMOVED)
        .final()
    )


@entity(description="A plugin in one organization: which version, its state, who installed it", domain=PluginsDomain)
class OrganizationPluginCoreEntity(BaseCoreEntity):
    """
    AI-CORE-BEGIN
    ROLE: What an organization runs.
    CONTRACT: Written under the organization's lock. Installing goes through installing to enabled or failed;
        disabling keeps the data.
    INVARIANTS: At most one row not removed per organization and plugin; a removed row stays in the history.
    AI-CORE-END
    """

    id: str = Field(description="Row id")
    organization_id: str = Field(description="The organization, from the domain organization")
    plugin_id: str = Field(description="The plugin installed")
    plugin_version_id: str = Field(description="The version the organization runs")
    state: OrganizationPluginLifecycle = Field(
        description="installing, enabled, disabled, failed, removing or removed"
    )
    reason: str | None = Field(default=None, description="Why the install failed; empty otherwise")
    installed_by: str = Field(description="The administrator's user in the organization who installed it")

    removal_scopes: Annotated[
        AssociationMany[PluginRemovalScopeCoreEntity], Inverse(field_name="installation")
    ] = Field(description="Distinct releases verified when this installation entered removal.")

    periods_as_subscriber: Annotated[AssociationMany[PluginEventPeriodCoreEntity], Inverse(field_name="subscriber")] = Field(
        description="Periods receiving optional events."
    )
    periods_as_provider: Annotated[AssociationMany[PluginEventPeriodCoreEntity], Inverse(field_name="provider")] = Field(
        description="Periods providing optional events."
    )
    journal_grants: Annotated[CompositeMany[OrganizationJournalGrantCoreEntity], Inverse(field_name="organization_plugin")] = Field(description="Declared journal grants.")

    valid_from_at: datetime = Field(description="Inclusive beginning of this installation history interval.")
    valid_to_at: datetime | None = Field(description="Exclusive interval end. NULL while current.")
    operation: str = Field(description="Operation opening this interval.")
    author: Annotated[AssociationOne[AccountCoreEntity] | None, NoInverse()] = Field(
        default=None, description="Account opening this interval, absent for a system change."
    )
    created_at: datetime = Field(description="When the install was asked for")
    updated_at: datetime | None = Field(default=None, description="When it last changed; empty if never")
