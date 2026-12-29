"""A reviewed plugin release, its lifecycle and its declared children."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Annotated

from maxitor.core.datamodel.plugins.organization_journal_grant import OrganizationJournalGrantCoreEntity
from maxitor.core.datamodel.plugins.plugin_event_capture import PluginEventCaptureCoreEntity
from maxitor.core.datamodel.plugins.plugin_event_journal import PluginEventJournalCoreEntity
from maxitor.core.datamodel.plugins.plugin_event_subscription import PluginEventSubscriptionCoreEntity
from maxitor.core.datamodel.plugins.plugin_event_type import PluginEventTypeCoreEntity
from maxitor.core.datamodel.plugins.plugin_extension_requirement import PluginExtensionRequirementCoreEntity
from maxitor.core.datamodel.plugins.plugin_optional_dependency_core_entity import PluginOptionalDependencyCoreEntity
from maxitor.core.datamodel.plugins.plugin_reference_target_core_entity import PluginReferenceTargetCoreEntity
from maxitor.core.datamodel.plugins.plugin_reference_use_core_entity import PluginReferenceUseCoreEntity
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
    value,
)
from aoa.action_machine.intents.entity import entity

if TYPE_CHECKING:
    from maxitor.core.datamodel.plugins.plugin_removal_scope_core_entity import PluginRemovalScopeCoreEntity
    from maxitor.core.plugins.entities import PluginCoreEntity, PluginDependencyCoreEntity, PluginNodeCoreEntity


class PluginVersionStateEntity(BaseStateEntity):
    """A version of a plugin: draft, active, rejected or withdrawn."""

    sort_order: int = Field(default=0, description="Display order of the states")

    DRAFT = value(code="draft", display_name="Draft", sort_order=1)
    ACTIVE = value(code="active", display_name="Active", sort_order=2)
    REJECTED = value(code="rejected", display_name="Rejected", sort_order=3)
    WITHDRAWN = value(code="withdrawn", display_name="Withdrawn", sort_order=4)


class PluginVersionLifecycle(Lifecycle[PluginVersionStateEntity]):
    """A version is checked once: active or rejected; an active one can be withdrawn and brought back."""

    _template = (
        Lifecycle()
        .state(PluginVersionStateEntity.DRAFT)
        .to(PluginVersionStateEntity.ACTIVE, PluginVersionStateEntity.REJECTED)
        .initial()
        .state(PluginVersionStateEntity.ACTIVE)
        .to(PluginVersionStateEntity.WITHDRAWN)
        .intermediate()
        .state(PluginVersionStateEntity.WITHDRAWN)
        .to(PluginVersionStateEntity.ACTIVE)
        .intermediate()
        .state(PluginVersionStateEntity.REJECTED)
        .final()
    )


@entity(description="One release x.y.z of a plugin: its wheel, its passport and its schema", domain=PluginsDomain)
class PluginVersionCoreEntity(BaseCoreEntity):
    """
    AI-CORE-BEGIN
    ROLE: What is checked, deployed and installed.
    CONTRACT: Starts as draft; the installer's check makes it active or rejected with the reason. Deployed once for
        all of Maxitor: its schema and database user are named when it is.
    INVARIANTS: Its wheel is named by its sha256 and never changes; only an active version of a listed plugin is
        installed.
    AI-CORE-END
    """

    id: str = Field(description="Version id")
    version: str = Field(description="The version, ^[0-9]+\\.[0-9]+\\.[0-9]+$")
    purl: str = Field(description="The wheel's source as a Package URL")
    sha256: str = Field(description="The wheel's SHA-256, 64 lower-case hexadecimal characters")
    core_range: str | None = Field(default=None, description="The core range of its passport; empty until checked")
    history_actions: list[str] | None = Field(
        default=None,
        description="The names of the actions its wheel holds: what a page's history may name; empty until checked",
    )
    history_compare: list[str] | None = Field(
        default=None,
        description="The comparisons its passport's history offers, which a page narrows; empty until checked",
    )
    state: PluginVersionLifecycle = Field(description="draft, active, rejected or withdrawn")
    reason: str | None = Field(
        default=None, description="Why it was rejected or why its check waits; empty when there is nothing to say"
    )
    schema_name: str | None = Field(default=None, description="Its schema once deployed; empty before")
    database_user: str | None = Field(default=None, description="Its database user once deployed; empty before")
    deployed_at: datetime | None = Field(default=None, description="When it was deployed; empty before")
    checked_at: datetime | None = Field(default=None, description="When its check ended; empty while draft")
    service_key_hash: str | None = Field(
        default=None,
        description="The SHA-256 of its service key, 64 lower-case hexadecimal characters; empty until deployed",
    )

    plugin: Annotated[
        AssociationOne[PluginCoreEntity],
        Inverse(PluginCoreEntity, "versions"),
    ] = Field(description="The plugin it is a version of")

    dependencies: Annotated[
        CompositeMany[PluginDependencyCoreEntity],
        Inverse(field_name="plugin_version"),
    ] = Field(description="The plugins it needs, from its passport")

    optional_dependencies: Annotated[
        CompositeMany[PluginOptionalDependencyCoreEntity],
        Inverse(field_name="plugin_version"),
    ] = Field(description="Providers this release can use when selected and eligible")

    removal_scopes: Annotated[
        AssociationMany[PluginRemovalScopeCoreEntity], Inverse(field_name="plugin_version")
    ] = Field(description="Accepted removals that include this exact release.")

    reference_targets: Annotated[
        AssociationMany[PluginReferenceTargetCoreEntity], Inverse(field_name="plugin_version")
    ] = Field(description="Public target types this release protects")
    reference_uses: Annotated[
        AssociationMany[PluginReferenceUseCoreEntity], Inverse(field_name="plugin_version")
    ] = Field(description="Direct uses of other plugins' public target types")

    event_types: Annotated[CompositeMany[PluginEventTypeCoreEntity], Inverse(field_name="plugin_version")] = Field(
        description="Declared event types."
    )
    event_subscriptions: Annotated[
        CompositeMany[PluginEventSubscriptionCoreEntity], Inverse(field_name="plugin_version")
    ] = Field(description="Declared event subscriptions.")
    event_captures: Annotated[CompositeMany[PluginEventCaptureCoreEntity], Inverse(field_name="plugin_version")] = (
        Field(description="Declared event captures.")
    )
    event_journals: Annotated[CompositeMany[PluginEventJournalCoreEntity], Inverse(field_name="plugin_version")] = (
        Field(description="Declared event journals.")
    )
    journal_grants: Annotated[
        CompositeMany[OrganizationJournalGrantCoreEntity], Inverse(field_name="plugin_version")
    ] = Field(description="Declared journal grants.")

    extension_requirements: Annotated[
        CompositeMany[PluginExtensionRequirementCoreEntity],
        Inverse(field_name="plugin_version"),
    ] = Field(description="Zero or more core extensions this plugin version requires")

    nodes: Annotated[
        CompositeMany[PluginNodeCoreEntity],
        Inverse(field_name="plugin_version"),
    ] = Field(description="Every node of its navigation, joined into an organization's tree while it is enabled")

    created_at: datetime = Field(description="When the version was added")
    updated_at: datetime | None = Field(default=None, description="When it last changed; empty if never")
