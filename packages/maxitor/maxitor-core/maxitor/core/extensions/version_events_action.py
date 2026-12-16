"""Read only the declared input contracts of an exact, eligible version."""

import json
from importlib.metadata import version
from typing import cast

from maxitor.core.extension_api.events import VersionParams, VersionResult
from maxitor.core.extensions.core_extension_role import CoreExtensionRole
from maxitor.core.extensions.private_action import private_action
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.storage.plugins_storage import PLUGINS_CONNECTION_KEY, PluginsStorage
from maxitor_plugin_sdk.core_target import select_core
from maxitor_plugin_sdk.events.projection import canonical

from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


@private_action
@meta(description="Read offered pairs or a receiver's declarations for one writer", domain=PluginsDomain)
@check_roles(CoreExtensionRole)
@connection(PluginsStorage, key=PLUGINS_CONNECTION_KEY, description="Verified release contracts")
class VersionEventsAction(BaseAction[VersionParams, VersionResult]):
    @summary_aspect("Return only the selected event contract or the applicable receiver rules")
    async def contracts_summary(
        self, params: VersionParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> VersionResult:
        _ = state, box
        store = cast(PluginsStorage, connections[PLUGINS_CONNECTION_KEY])
        rules = []
        payload = None
        offered = False
        capture = params.owner == "core" or await store.event_capture(params.release) is not None
        if params.owner == "core":
            core = select_core(version("maxitor")).writer
            if core is None or params.release != version("maxitor"):
                raise ValueError("core event catalog unavailable")
            event = core.contract["catalog"].get("core:" + params.event)
            if event:
                payload = canonical(event["payload"]).decode()
                offered = {"channel": params.channel, "level": params.level} in event["pairs"]
        elif params.owner == params.writer:
            source = await store.event_declaration(params.release, params.event, params.channel, params.level)
            if source:
                payload = source.payload_schema
                offered = bool(len(source.offers))
        else:
            for rule in await store.event_rules(params.release, params.writer):
                rules.append(
                    canonical(
                        {
                            "from": rule.writer_key,
                            "receiver": rule.receiver,
                            "schema": json.loads(rule.receiver_schema)["envelope"],
                            "events": "any" if rule.any_event else [item.name for item in rule.names.entities],
                            "channels": "any" if rule.any_channel else list(rule.channels.ids),
                            "levels": "any" if rule.any_level else list(rule.levels.ids),
                        }
                    ).decode()
                )
            if not rules:
                raise ValueError("missing verified subscription")
        return VersionResult(
            owner=params.owner,
            release=params.release,
            rules=tuple(rules),
            payload=payload,
            offered=offered,
            capture=capture,
        )


@private_action
@meta(description="Dispatch an exact release read", domain=PluginsDomain)
@check_roles(CoreExtensionRole)
@connection(PluginsStorage, key=PLUGINS_CONNECTION_KEY, description="Guarded release declarations")
@depends(VersionEventsAction, mode=UseCase.include, description="Resolve one active version")
class DispatchVersionEventsAction(BaseAction[VersionParams, VersionResult]):
    @summary_aspect("Run the checked release read")
    async def read_summary(
        self, params: VersionParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> VersionResult:
        _ = state
        return await box.run(VersionEventsAction, params, connections)
