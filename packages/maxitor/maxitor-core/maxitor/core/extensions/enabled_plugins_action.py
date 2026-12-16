"""Discover organization subscribers and the journal grant independently."""

from typing import cast

from maxitor.core.extension_api.events import EnabledParams, EnabledResult, Installation
from maxitor.core.extensions.core_extension_role import CoreExtensionRole
from maxitor.core.extensions.private_action import private_action
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.storage.plugins_storage import PLUGINS_CONNECTION_KEY, PluginsStorage
from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID

from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


@private_action
@meta(description="Discover distinct direct subscribers and journal approval", domain=PluginsDomain)
@check_roles(CoreExtensionRole)
@connection(PluginsStorage, key=PLUGINS_CONNECTION_KEY, description="Guarded installation history")
class EnabledPluginsAction(BaseAction[EnabledParams, EnabledResult]):
    @summary_aspect("Separate the source, direct subscribers and explicitly approved journal")
    async def eligible_summary(
        self, params: EnabledParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> EnabledResult:
        _ = state, box
        store = cast(PluginsStorage, connections[PLUGINS_CONNECTION_KEY])
        organization = await store.event_organization(str(params.organization))
        if organization is None:
            raise ValueError("organization unavailable")
        source = journal = None
        candidates: dict[str, Installation] = {}
        for row in await store.event_installations(params.organization, params.writer):
            version = row.release.entity
            if version is None or version.plugin.entity is None:
                raise ValueError("incomplete installation")
            key = version.plugin.entity.passport_id
            item = Installation(key=key, installation=row.id, release=version.id, since=row.since)
            if key == params.writer:
                source = item
            if key == JOURNAL_ID:
                if row.grant and row.grant.entity:
                    journal = item.model_copy(
                        update={"generation": row.grant.entity.generation, "granted": row.grant.entity.started_at}
                    )
            elif row.subscriber:
                candidates[key] = item
        return EnabledResult(
            organization=params.organization,
            address=organization.code,
            source=source,
            candidates=tuple(candidates.values()),
            journal=journal,
        )


@private_action
@meta(description="Dispatch a scoped installation read", domain=PluginsDomain)
@check_roles(CoreExtensionRole)
@connection(PluginsStorage, key=PLUGINS_CONNECTION_KEY, description="Guarded installations")
@depends(EnabledPluginsAction, mode=UseCase.include, description="Resolve installations in this organization")
class DispatchEnabledPluginsAction(BaseAction[EnabledParams, EnabledResult]):
    @summary_aspect("Run the checked installation read")
    async def read_summary(
        self, params: EnabledParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> EnabledResult:
        _ = state
        return await box.run(EnabledPluginsAction, params, connections)
