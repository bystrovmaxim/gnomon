"""Nested registry reads. The transaction belongs exclusively to the outer action."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any, Literal, cast
from uuid import UUID

from maxitor.core.datamodel.platform.enabled_extension import EnabledExtension
from maxitor.core.datamodel.platform.event_service_key import EventServiceKeyCoreEntity
from maxitor.core.datamodel.plugins.channel_enum_entity import ChannelEnumEntity
from maxitor.core.datamodel.plugins.event_installation import EventInstallationCoreEntity
from maxitor.core.datamodel.plugins.level_enum_entity import LevelEnumEntity
from maxitor.core.datamodel.plugins.organization_journal_grant import OrganizationJournalGrantCoreEntity
from maxitor.core.datamodel.plugins.plugin_event_capture import PluginEventCaptureCoreEntity
from maxitor.core.datamodel.plugins.plugin_event_journal import PluginEventJournalCoreEntity
from maxitor.core.datamodel.plugins.plugin_event_name import PluginEventNameCoreEntity
from maxitor.core.datamodel.plugins.plugin_event_offer import PluginEventOfferCoreEntity
from maxitor.core.datamodel.plugins.plugin_event_period_core_entity import PluginEventPeriodCoreEntity
from maxitor.core.datamodel.plugins.plugin_event_subscription import PluginEventSubscriptionCoreEntity
from maxitor.core.datamodel.plugins.plugin_event_type import PluginEventTypeCoreEntity
from maxitor.core.datamodel.plugins.plugin_extension_requirement import PluginExtensionRequirementCoreEntity
from maxitor.core.datamodel.plugins.plugin_optional_dependency_core_entity import PluginOptionalDependencyCoreEntity
from maxitor.core.datamodel.plugins.plugin_reference_target_core_entity import PluginReferenceTargetCoreEntity
from maxitor.core.datamodel.plugins.plugin_reference_use_core_entity import PluginReferenceUseCoreEntity
from maxitor.core.datamodel.plugins.plugin_removal_scope_core_entity import PluginRemovalScopeCoreEntity
from maxitor.core.datamodel.plugins.removal_table_core_entity import RemovalTableCoreEntity
from maxitor.core.entities import AccountCoreEntity, OrganizationCoreEntity, UserCoreEntity
from maxitor.core.plugins.entities import (
    FrontendGenerationCoreEntity,
    OrganizationPluginCoreEntity,
    PluginBuildCoreEntity,
    PluginCoreEntity,
    PluginDependencyCoreEntity,
    PluginNodeCoreEntity,
    PluginProcessCoreEntity,
    PluginVersionCoreEntity,
)
from maxitor.core.plugins.removal_target import RemovalTarget
from maxitor.core.plugins.storage.plugin_event_storage import PluginEventStorage
from maxitor_plugin_sdk.extensions.release import Release as ExtensionRelease
from maxitor_plugin_sdk.references.model.reference_admission_core_entity import ReferenceAdmissionCoreEntity

from aoa.action_machine.intents.entities import entities
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.resources.sql.sql_storage_wrapper import SqlStorageWrapper

if TYPE_CHECKING:
    from maxitor.core.plugins.storage.plugin_registry_storage import PluginRegistryStorage
    from maxitor.core.schemas import CoreSchemas

REGISTRY_ENTITIES = (
    AccountCoreEntity,
    ReferenceAdmissionCoreEntity,
    UserCoreEntity,
    PluginOptionalDependencyCoreEntity,
    PluginReferenceTargetCoreEntity,
    PluginReferenceUseCoreEntity,
    PluginRemovalScopeCoreEntity,
    RemovalTableCoreEntity,
    EventInstallationCoreEntity,
    PluginEventPeriodCoreEntity,
    EventServiceKeyCoreEntity,
    OrganizationCoreEntity,
    PluginEventTypeCoreEntity,
    PluginEventOfferCoreEntity,
    PluginEventSubscriptionCoreEntity,
    PluginEventNameCoreEntity,
    PluginEventCaptureCoreEntity,
    PluginEventJournalCoreEntity,
    OrganizationJournalGrantCoreEntity,
    ChannelEnumEntity,
    LevelEnumEntity,
    PluginCoreEntity,
    PluginVersionCoreEntity,
    PluginExtensionRequirementCoreEntity,
    EnabledExtension,
    PluginDependencyCoreEntity,
    PluginNodeCoreEntity,
    OrganizationPluginCoreEntity,
    PluginProcessCoreEntity,
    PluginBuildCoreEntity,
    FrontendGenerationCoreEntity,
)


@meta(description="Registry facts on the transaction held by the caller")
@entities(*REGISTRY_ENTITIES)
class PluginRegistryStorageWrapper(SqlStorageWrapper):
    """Expose only the reads needed by the nested registry decision."""

    _setup: CoreSchemas | None = None

    @classmethod
    def for_setup(cls, session: Any, schemas: CoreSchemas) -> PluginRegistryStorageWrapper:
        """Borrow the authorized setup session without starting another transaction."""
        wrapper = cls(session)
        wrapper._setup = schemas
        return wrapper

    async def event_inventory(self, *, writing: bool = False) -> list[PluginVersionCoreEntity]:
        if self._setup is not None:
            if writing:
                raise ValueError("setup cannot publish a release")
            return await PluginEventStorage.setup_inventory(self._connection_manager, self._setup)
        if writing:
            return await self._reader.event_inventory(writing=True)
        return await self._reader.event_inventory()

    @classmethod
    def get_wrapper_class(cls) -> type[PluginRegistryStorageWrapper]:
        return cls

    @property
    def _reader(self) -> PluginRegistryStorage | PluginRegistryStorageWrapper:
        return cast("PluginRegistryStorage | PluginRegistryStorageWrapper", self._connection_manager)

    async def active_extensions(self) -> tuple[EnabledExtension, ...]:
        return await self._reader.active_extensions()

    async def reference_versions(self) -> tuple[PluginVersionCoreEntity, ...]:
        return await self._reader.reference_versions()

    async def reference_gates(self, namespace: str, organization: UUID | None = None) -> tuple[ReferenceAdmissionCoreEntity, ...]:
        return await self._reader.reference_gates(namespace, organization)

    async def preceding_installations(
        self, organization: UUID, plugin: str, installation: UUID
    ) -> list[OrganizationPluginCoreEntity]:
        return await self._reader.preceding_installations(organization, plugin, installation)

    async def removal_releases(self, plugin: str) -> list[PluginVersionCoreEntity]:
        return await self._reader.removal_releases(plugin)

    async def removal_layout(self, release: UUID) -> tuple[RemovalTableCoreEntity, ...]:
        return await self._reader.removal_layout(release)

    async def populated_tables(
        self, organization: UUID, release: PluginVersionCoreEntity, tables: tuple[str, ...]
    ) -> list[RemovalTableCoreEntity]:
        return await self._reader.populated_tables(organization, release, tables)

    async def record_removal(
        self, target: RemovalTarget, at: datetime, operation: str, *, complete: bool = False,
    ) -> None:
        await self._reader.record_removal(target, at, operation, complete=complete)

    async def lock_removal(self, organization: UUID) -> datetime:
        return await self._reader.lock_removal(organization)

    async def delete_removal_rows(self, organization: UUID, table: RemovalTableCoreEntity, limit: int) -> int:
        return await self._reader.delete_removal_rows(organization, table, limit)

    async def has_removal_rows(self, organization: UUID, table: RemovalTableCoreEntity) -> bool:
        return await self._reader.has_removal_rows(organization, table)

    async def count_removal_rows(self, organization: UUID, tables: tuple[RemovalTableCoreEntity, ...]) -> int:
        return await self._reader.count_removal_rows(organization, tables)

    async def removal_installation(
        self, organization: UUID, installation: UUID
    ) -> OrganizationPluginCoreEntity | None:
        return await self._reader.removal_installation(organization, installation)

    async def installation_intervals(
        self, organization: UUID, installation: UUID
    ) -> list[OrganizationPluginCoreEntity]:
        return await self._reader.installation_intervals(organization, installation)

    async def removal_scopes(
        self, organization: UUID, installation: UUID
    ) -> list[PluginRemovalScopeCoreEntity]:
        return await self._reader.removal_scopes(organization, installation)

    async def insert_removal_scope(self, scope: PluginRemovalScopeCoreEntity) -> None:
        await self._reader.insert_removal_scope(scope)

    async def handover_installation(self, organization: UUID, installation: UUID) -> OrganizationPluginCoreEntity:
        return await self._reader.handover_installation(organization, installation)

    async def handover_version(self, version: UUID, plugin: str, *, lock: bool) -> PluginVersionCoreEntity:
        return await self._reader.handover_version(version, plugin, lock=lock)

    async def close_reference_gate(self, namespace: str, gate: ReferenceAdmissionCoreEntity, operation: UUID) -> None:
        await self._reader.close_reference_gate(namespace, gate, operation)

    async def open_reference_gate(self, namespace: str, gate: ReferenceAdmissionCoreEntity) -> None:
        await self._reader.open_reference_gate(namespace, gate)

    async def copy_organization(self, organization: UUID, source: PluginVersionCoreEntity, target: PluginVersionCoreEntity) -> None:
        await self._reader.copy_organization(organization, source, target)

    async def transfer_references(
        self, organization: UUID, installation: UUID, operation: UUID, source: PluginVersionCoreEntity,
        target: PluginVersionCoreEntity, previous_roles: tuple[str, ...], proposed_roles: tuple[str, ...],
        *, verify_only: bool = False,
    ) -> None:
        await self._reader.transfer_references(
            organization, installation, operation, source, target, previous_roles, proposed_roles, verify_only=verify_only,
        )

    def selected_extensions(self) -> tuple[ExtensionRelease, ...] | None:
        return self._reader.selected_extensions()

    async def event_links(
        self, organization: UUID, writer: str | None, subscriber: UUID | None,
    ) -> list[tuple[OrganizationPluginCoreEntity, PluginVersionCoreEntity]]:
        return await self._reader.event_links(organization, writer, subscriber)

    async def removal_event_losses(self, organization: UUID, provider: UUID) -> list[PluginEventPeriodCoreEntity]:
        return await self._reader.removal_event_losses(organization, provider)

    async def event_periods(
        self, organization: UUID, writer: str | None, subscriber: UUID | None,
        *, endpoint: UUID | None = None, at: datetime | None = None,
    ) -> list[PluginEventPeriodCoreEntity]:
        if endpoint is None and at is None:
            return await self._reader.event_periods(organization, writer, subscriber)
        return await self._reader.event_periods(organization, writer, subscriber, endpoint=endpoint, at=at)

    async def event_versions(self, versions: list[str]) -> list[PluginVersionCoreEntity]:
        return await self._reader.event_versions(versions)

    async def visible_event_writers(self, organization: UUID, writers: list[str]) -> list[PluginCoreEntity]:
        return await self._reader.visible_event_writers(organization, writers)

    async def event_rules(self, release: str, writer: str | None) -> list[PluginEventSubscriptionCoreEntity]:
        return await self._reader.event_rules(release, writer)

    async def access_periods(self, organization: UUID) -> list[OrganizationPluginCoreEntity]:
        return await self._reader.access_periods(organization)

    async def active_period(self, organization: UUID, installation: UUID) -> EventInstallationCoreEntity:
        return await self._reader.active_period(organization, installation)

    async def last_journal_grant(self, organization: str) -> OrganizationJournalGrantCoreEntity | None:
        return await self._reader.last_journal_grant(organization)

    async def end_journal_grant(
        self, grant: OrganizationJournalGrantCoreEntity, user: str, account: str, when: datetime,
    ) -> None:
        await self._reader.end_journal_grant(grant, user, account, when)

    async def open_event_period(self, period: PluginEventPeriodCoreEntity) -> None:
        await self._reader.open_event_period(period)

    async def end_event_periods(self, organization: UUID, ids: tuple[UUID, ...], at: datetime) -> None:
        await self._reader.end_event_periods(organization, ids, at)

    async def selections(self, organization: str, at: datetime | None = None) -> list[OrganizationPluginCoreEntity]:
        return await self._reader.selections(organization, at)

    async def releases(self, versions: list[str]) -> list[PluginVersionCoreEntity]:
        return await self._reader.releases(versions)

    async def journal_access(self, organization: str) -> OrganizationJournalGrantCoreEntity | None:
        return await self._reader.journal_access(organization)

    async def approval_facts(
        self,
        organization: str,
        attempt: str,
        started: datetime,
        subset: Literal["all", "approved_at_review", "approved_now", "same_generation"],
    ) -> list[OrganizationPluginCoreEntity]:
        return await self._reader.approval_facts(organization, attempt, started, subset)

    async def gateway_organization(self, code: str) -> OrganizationCoreEntity | None:
        return await self._reader.gateway_organization(code)

    async def active_member(self, organization: str, account: str) -> UserCoreEntity | None:
        return await self._reader.active_member(organization, account)

    async def running(self, version: str, kind: str) -> PluginProcessCoreEntity | None:
        return await self._reader.running(version, kind)
