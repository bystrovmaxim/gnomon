"""Discover every accepted removal independently of installation and build polling."""

from typing import cast
from uuid import UUID

from maxitor.core.plugins.installer_role import InstallerRole
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.removal_target import RemovalTarget
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from pydantic import Field

from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class TakeUpRemovalsParams(BaseParams):
    """No organization filter: the installer services every unfinished pair."""


class TakeUpRemovalsResult(BaseResult):
    targets: tuple[RemovalTarget, ...] = Field(description="Oldest candidates first, without changing their history")


@meta(description="Discover unfinished organization plugin removals", domain=PluginsDomain)
@check_roles(InstallerRole)
@connection(PluginRegistryStorage, key=REGISTRY, description="Installer registry read")
class TakeUpRemovalsAction(BaseAction[TakeUpRemovalsParams, TakeUpRemovalsResult]):
    @summary_aspect("Resolve the current passport for each queued installation")
    async def scan_summary(
        self, params: TakeUpRemovalsParams, state: BaseState, box: ToolsBox, connections: Connections,
    ) -> TakeUpRemovalsResult:
        registry = cast(PluginRegistryStorage, connections[REGISTRY])
        rows = await registry.removal_candidates()
        identities = tuple(sorted({UUID(row.plugin_id) for row in rows}))
        names = {p.id: p.passport_id for p in await registry.removal_passports(identities)} if rows else {}
        return TakeUpRemovalsResult(targets=tuple(
            RemovalTarget(
                organization=UUID(row.organization_id), plugin=UUID(row.plugin_id), installation=UUID(row.id),
                release=UUID(row.plugin_version_id), passport_id=names[row.plugin_id],
            )
            for row in rows if row.plugin_id in names
        ))
