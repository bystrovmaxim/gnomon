"""Discover organization subscribers and the journal grant independently."""

from typing import cast
from uuid import UUID

from maxitor.core.datamodel.plugins.event_installation import EventInstallationCoreEntity
from maxitor.core.extension_api.events import EnabledParams, EnabledResult, EventCoverage, Installation
from maxitor.core.extensions.core_extension_role import CoreExtensionRole
from maxitor.core.extensions.event_read_scope import current
from maxitor.core.extensions.private_action import private_action
from maxitor.core.plugins.actions.resolve_event_subscriptions_action import (
    EventSubscriptionsParams,
    ResolveEventSubscriptionsAction,
)
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY
from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import PluginRegistryStorageWrapper
from maxitor.core.plugins.storage.plugins_storage import PLUGINS_CONNECTION_KEY, PluginsStorage
from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID

from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


@private_action
@meta(description="Discover distinct direct subscribers and journal approval", domain=PluginsDomain)
@check_roles(CoreExtensionRole)
@connection(PluginRegistryStorageWrapper, key=REGISTRY, description="Optional coverage under the same guard")
@connection(PluginsStorage, key=PLUGINS_CONNECTION_KEY, description="Guarded installation history")
@depends(ResolveEventSubscriptionsAction, mode=UseCase.extend, description="Review current direct optional rules")
class EnabledPluginsAction(BaseAction[EnabledParams, EnabledResult]):
    @result_instance("directory", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("address", str, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Read installations in one enabled lifetime under the caller's guard")
    async def directory_aspect(
        self, params: EnabledParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, object]:
        _ = state, box
        store = cast(PluginsStorage, connections[PLUGINS_CONNECTION_KEY])
        organization = await store.event_directory(params.organization, params.writer)
        if organization is None:
            raise ValueError("organization unavailable")
        return {"directory": list(organization.event_installations.entities), "address": organization.code}

    @result_instance("directory", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("address", str, required=True)  # type: ignore[untyped-decorator]
    @result_instance("coverage", dict, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Group reviewed ordinals by the concrete open period of this exact offer")
    async def coverage_aspect(
        self, params: EnabledParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, object]:
        scope = current.get()
        rows = cast(list[EventInstallationCoreEntity], state["directory"])
        optional = {row.id: row.release.id for row in rows if row.optional}
        coverage: dict[UUID, dict[UUID, EventCoverage]] = {}
        if not optional or scope is None or scope.offer is None:
            return {"directory": rows, "address": state["address"], "coverage": coverage}
        decision = await box.run(
            ResolveEventSubscriptionsAction,
            EventSubscriptionsParams(organization=params.organization, writer=params.writer),
            {REGISTRY: connections[REGISTRY]},
        )
        for rule in decision.rules:
            if rule.reason != "connected" or optional.get(rule.subscriber) != rule.release:
                continue
            if rule.writer != params.writer or rule.provider_release != scope.release:
                continue
            for match in rule.matches:
                if match.period_id is None or match.started_at is None:
                    continue
                if (match.event_name, match.channel, match.level) != scope.offer:
                    continue
                periods = coverage.setdefault(rule.subscriber, {})
                previous = periods.get(match.period_id)
                periods[match.period_id] = EventCoverage(
                    id=match.period_id, started_at=match.started_at, event_name=match.event_name,
                    channel=match.channel, level=match.level, full_input=match.full_input,
                    ordinals=(*(previous.ordinals if previous else ()), rule.ordinal),
                )
        return {"directory": rows, "address": state["address"], "coverage": coverage}

    @summary_aspect("Separate the source, direct subscribers and explicitly approved journal")
    async def eligible_summary(
        self, params: EnabledParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> EnabledResult:
        _ = box, connections
        coverage = cast(dict[UUID, dict[UUID, EventCoverage]], state["coverage"])
        source = journal = None
        candidates: dict[str, Installation] = {}
        for row in cast(list[EventInstallationCoreEntity], state["directory"]):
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
                candidates[key] = item.model_copy(update={"required_since": row.required_since})
            elif row.id in coverage:
                candidates[key] = item.model_copy(update={"coverage": tuple(coverage[row.id].values())})
        return EnabledResult(
            organization=params.organization,
            address=str(state["address"]),
            source=source,
            candidates=tuple(candidates.values()),
            journal=journal,
        )


@private_action
@meta(description="Dispatch a scoped installation read", domain=PluginsDomain)
@check_roles(CoreExtensionRole)
@connection(PluginRegistryStorageWrapper, key=REGISTRY, description="Optional coverage under the same guard")
@connection(PluginsStorage, key=PLUGINS_CONNECTION_KEY, description="Guarded installations")
@depends(EnabledPluginsAction, mode=UseCase.include, description="Resolve installations in this organization")
class DispatchEnabledPluginsAction(BaseAction[EnabledParams, EnabledResult]):
    @summary_aspect("Run the checked installation read")
    async def read_summary(
        self, params: EnabledParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> EnabledResult:
        _ = state
        return await box.run(EnabledPluginsAction, params, connections)
