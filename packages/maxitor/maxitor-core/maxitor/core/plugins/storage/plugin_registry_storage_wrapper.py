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
from maxitor.core.entities import OrganizationCoreEntity, UserCoreEntity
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

from aoa.action_machine.intents.entities import entities
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.resources.sql.sql_storage_wrapper import SqlStorageWrapper

if TYPE_CHECKING:
    from maxitor.core.plugins.storage.plugin_registry_storage import PluginRegistryStorage
    from maxitor.core.schemas import CoreSchemas

REGISTRY_ENTITIES = (
    UserCoreEntity,
    PluginOptionalDependencyCoreEntity,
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
            from maxitor.core.plugins.storage.plugin_registry_storage import PluginRegistryStorage

            if writing:
                raise ValueError("setup cannot publish a release")
            return await PluginRegistryStorage.setup_inventory(self._connection_manager, self._setup)
        if writing:
            return await self._reader.event_inventory(writing=True)
        return await self._reader.event_inventory()

    @classmethod
    def get_wrapper_class(cls) -> type[PluginRegistryStorageWrapper]:
        return cls

    @property
    def _reader(self) -> PluginRegistryStorage | PluginRegistryStorageWrapper:
        return cast("PluginRegistryStorage | PluginRegistryStorageWrapper", self._connection_manager)

    async def event_links(
        self, organization: UUID, writer: str | None, subscriber: UUID | None,
    ) -> list[tuple[OrganizationPluginCoreEntity, PluginVersionCoreEntity]]:
        return await self._reader.event_links(organization, writer, subscriber)

    async def event_periods(
        self, organization: UUID, writer: str | None, subscriber: UUID | None,
    ) -> list[PluginEventPeriodCoreEntity]:
        return await self._reader.event_periods(organization, writer, subscriber)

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

    async def active_member(self, organization: str, account: str) -> UserCoreEntity | None:
        return await self._reader.active_member(organization, account)

    async def running(self, version: str, kind: str) -> PluginProcessCoreEntity | None:
        return await self._reader.running(version, kind)
