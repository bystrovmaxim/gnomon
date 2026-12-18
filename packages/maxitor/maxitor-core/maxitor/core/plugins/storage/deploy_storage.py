"""Existing installer queue and build operations. Registry lifecycle changes use PluginRegistryStorage."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any

from maxitor.core.datamodel.platform.enabled_extension import EnabledExtension
from maxitor.core.datamodel.plugins.channel_enum_entity import ChannelEnumEntity
from maxitor.core.datamodel.plugins.event_installation import EventInstallationCoreEntity
from maxitor.core.datamodel.plugins.level_enum_entity import LevelEnumEntity
from maxitor.core.datamodel.plugins.plugin_event_capture import PluginEventCaptureCoreEntity
from maxitor.core.datamodel.plugins.plugin_event_journal import PluginEventJournalCoreEntity
from maxitor.core.datamodel.plugins.plugin_event_name import PluginEventNameCoreEntity
from maxitor.core.datamodel.plugins.plugin_event_offer import PluginEventOfferCoreEntity
from maxitor.core.datamodel.plugins.plugin_event_subscription import PluginEventSubscriptionCoreEntity
from maxitor.core.datamodel.plugins.plugin_event_type import PluginEventTypeCoreEntity
from maxitor.core.datamodel.plugins.plugin_extension_requirement import PluginExtensionRequirementCoreEntity
from maxitor.core.plugins.entities import OrganizationPluginCoreEntity, PluginCoreEntity, PluginVersionCoreEntity
from maxitor.core.plugins.storage.plugins_storage import PluginsStorage
from maxitor.core.schemas import CoreSchemas

from aoa.action_machine.intents.entities import entities
from aoa.action_machine.intents.meta import meta

#: Connection key under which the installer's actions receive this storage.
DEPLOY_CONNECTION_KEY = "deploy"
#: How many connections one version's user may hold at once.
CONNECTION_LIMIT = 20


@dataclass(frozen=True)
class CoreKey:
    """A key from a plugin's table to a table of the core, from ``foreign-keys.yaml``, already checked."""

    table: str
    columns: tuple[str, ...]
    target: str
    references: tuple[str, ...]

    @property
    def name(self) -> str:
        """``xfk_`` and 16 characters of the declaration's hash: the same declaration, the same name."""
        text = f"{self.table}({','.join(self.columns)})->{self.target}({','.join(self.references)})"
        return "xfk_" + hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


@meta(description="The installer's connection: the plugin queue and frontend build records")
@entities(
    EventInstallationCoreEntity,
    PluginCoreEntity,
    PluginVersionCoreEntity,
    OrganizationPluginCoreEntity,
    PluginExtensionRequirementCoreEntity,
    EnabledExtension,
    PluginEventTypeCoreEntity,
    PluginEventOfferCoreEntity,
    PluginEventSubscriptionCoreEntity,
    PluginEventNameCoreEntity,
    PluginEventCaptureCoreEntity,
    PluginEventJournalCoreEntity,
    ChannelEnumEntity,
    LevelEnumEntity,
)
class DeployStorage(PluginsStorage):
    """Legacy installer queue, marketplace publication and frontend build records."""

    def __init__(self, *, schemas: CoreSchemas | None = None, **connection: Any) -> None:
        super().__init__(**connection)
        self._schemas = schemas or CoreSchemas()
