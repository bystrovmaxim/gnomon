"""One event admission decision for draft, lifecycle and setup transactions."""

from __future__ import annotations

import json
from hashlib import sha256
from importlib.metadata import version
from typing import Any, cast

from maxitor.core.errors import ConflictError
from maxitor.core.extensions.event_intake import OPTIONAL_EVENTS_CORE_RANGE, OPTIONAL_EVENTS_RANGE
from maxitor.core.plugins.entities import PluginVersionCoreEntity
from maxitor.core.plugins.installer_role import InstallerRole
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY
from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import PluginRegistryStorageWrapper
from maxitor.core.roles import AccountRole
from maxitor_plugin_sdk.compat import within
from maxitor_plugin_sdk.core_target import select_core
from maxitor_plugin_sdk.events.inventory import checked_writers
from maxitor_plugin_sdk.events.journal_policy import DISTRIBUTION, JOURNAL_ID
from maxitor_plugin_sdk.events.release import Release
from maxitor_plugin_sdk.events.subscription import review_subscriptions
from maxitor_plugin_sdk.events.subscription_review import SubscriptionReview
from pydantic import Field

from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class EventInventoryParams(BaseParams):
    candidate: str = Field(default="", description="Draft passport serialized by the wheel reader")
    contract: str = Field(default="", description="Verified contract of that same draft")
    distribution: str = Field(default="", description="Checked wheel distribution for a reserved journal")
    digest: str = Field(default="", description="Expected wheel SHA-256")
    activation: bool = Field(default=False, description="Verify live and selected bindings for an organization change")
    version_id: str = Field(default="", description="Exact listed release at final admission")
    installed_ids: tuple[str, ...] = Field(default=(), description="Installed releases covered by the setup guard")
    proposed_events: str | None = Field(default=None, description="Events release proposed by deployment setup")
    core_version: str = Field(default="", description="Proposed core version, otherwise the running core")
    core_writer: Release | None = Field(default=None, description="Event evidence of the proposed core")


class EventInventoryResult(BaseResult):
    diagnostics: tuple[SubscriptionReview, ...] = Field(description="Optional checks only, never a delivery grant")


@meta(description="Review event declarations against individual immutable releases", domain=PluginsDomain)
@check_roles(AccountRole, InstallerRole)
@connection(PluginRegistryStorageWrapper, key=REGISTRY, description="The registry on the caller's transaction")
class CheckEventInventoryAction(BaseAction[EventInventoryParams, EventInventoryResult]):
    """Review all affected declarations without acquiring dependencies or authorizing delivery."""

    @result_instance("releases", list, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Pin the selected releases and verify the reviewed wheel and journal identity")
    async def inventory_aspect(
        self, params: EventInventoryParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        _ = state, box
        store = cast(PluginRegistryStorageWrapper, connections[REGISTRY])
        if sum(map(bool, (params.candidate, params.version_id, params.installed_ids))) != 1:
            raise ConflictError("event_contract", detail="expected one event review target")
        try:
            releases = await store.event_inventory(writing=bool(params.candidate))
        except (ValueError, LookupError) as error:
            raise ConflictError("event_contract", detail=str(error)) from None
        by_id = {v.id: v for v in releases}
        for key in (params.version_id,) if params.version_id else params.installed_ids:
            if key not in by_id:
                raise ConflictError("event_contract", detail=f"version {key}: missing reviewed release")
            release = by_id[key]
            plugin = release.plugin.entity
            if plugin is None:
                raise ConflictError("event_contract", detail=f"version {key}: missing plugin identity")
            label = f"{plugin.passport_id} {release.version}"
            if params.digest and release.sha256 != params.digest:
                raise ConflictError("event_contract", detail=f"{label}: reviewed wheel digest changed")
            if plugin.passport_id == JOURNAL_ID and not release.event_journals.ids:
                raise ConflictError("journal_approval", detail=f"{label}: separate journal approval required")
        return {"releases": releases}

    @result_instance("writers", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("core", str, required=True)  # type: ignore[untyped-decorator]
    @result_instance("releases", list, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Verify stored schema digests and compare distinct public releases in version order")
    async def writers_aspect(
        self, params: EventInventoryParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        _ = box, connections
        releases = cast(list[PluginVersionCoreEntity], state["releases"])
        writers = []
        core, source = params.core_version, params.core_writer
        try:
            if not core:
                target = select_core(version("maxitor"))
                core, source = target.passport.version, target.writer
            if source:
                writers.append(source)
            for release in releases:
                plugin = release.plugin.entity
                if plugin is None:
                    raise ValueError(f"version {release.id}: missing plugin identity")
                events = {}
                for item in release.event_types.entities:
                    name = f"{plugin.passport_id}:{item.name}"
                    if sha256(item.payload_schema.encode()).hexdigest() != item.schema_digest:
                        raise ValueError(f"{name} {release.version}: payload schema digest mismatch")
                    if item.offers.ids:
                        events[name] = {
                            "qualified_name": name,
                            "organization": "address",
                            "payload": json.loads(item.payload_schema),
                            "pairs": [{"channel": o.channel.id, "level": o.level.id} for o in item.offers.entities],
                        }
                evidence = {
                    "producer": plugin.passport_id,
                    "version": release.version,
                    "events": events,
                    "capture": bool(release.event_captures.ids),
                }
                writers.append(Release.of(evidence, release.sha256, short_name=plugin.name))
            if params.candidate:
                draft = json.loads(params.candidate)
                evidence = (
                    json.loads(params.contract)
                    if params.contract
                    else {
                        "producer": draft["id"],
                        "version": draft["version"],
                        "events": {},
                        "capture": False,
                    }
                )
                writers.append(Release.of(evidence, params.digest, short_name=draft["name"]))
            return {"core": core, "writers": checked_writers(writers), "releases": releases}
        except (ValueError, LookupError) as error:
            raise ConflictError("event_contract", detail=str(error)) from None

    @result_instance("writers", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("affected", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("checks", tuple, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Check the draft and select only its dependents or the requested installations")
    async def subscribers_aspect(
        self, params: EventInventoryParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        _ = box, connections
        writers = cast(tuple[Release, ...], state["writers"])
        releases = cast(list[PluginVersionCoreEntity], state["releases"])
        checks: tuple[SubscriptionReview, ...] = ()
        try:
            if params.candidate:
                draft = json.loads(params.candidate)
                contract = json.loads(params.contract) if params.contract else {}
                checks = review_subscriptions(
                    draft, contract.get("receivers", {}), writers, distribution=params.distribution
                )
                affected = [
                    v for v in releases if any(r.writer_key == draft["id"] for r in v.event_subscriptions.entities)
                ]
            else:
                selected = {params.version_id} if params.version_id else set(params.installed_ids)
                affected = [v for v in releases if v.id in selected]
            core = cast(str, state["core"])
            for release in affected:
                if not release.event_subscriptions.ids and not release.event_journals.ids:
                    continue
                if not release.core_range or not within(core, release.core_range):
                    plugin = release.plugin.entity
                    label = f"{plugin.passport_id if plugin else release.id} {release.version}"
                    raise ValueError(f"{label} requires.maxitor: incompatible core {core}")
            return {"writers": writers, "affected": affected, "checks": checks}
        except (ValueError, LookupError) as error:
            raise ConflictError("event_contract", detail=str(error)) from None

    @result_instance("writers", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("affected", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("checks", tuple, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Require supporting active and selected bindings only for a release with optional event rules")
    async def binding_aspect(self, params: EventInventoryParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        _ = box
        affected = cast(list[PluginVersionCoreEntity], state["affected"])
        optional = any(
            {d.passport_id for d in release.optional_dependencies.entities}
            & {s.writer_key for s in release.event_subscriptions.entities}
            for release in affected
        )
        if optional and params.installed_ids:
            if not within(params.core_version, OPTIONAL_EVENTS_CORE_RANGE):
                raise ConflictError("core_range", range=OPTIONAL_EVENTS_CORE_RANGE, detail="Optional event delivery requires a supporting core")
            if not params.proposed_events or not within(params.proposed_events, OPTIONAL_EVENTS_RANGE):
                raise ConflictError(
                    "extension_range", extension="events", range=OPTIONAL_EVENTS_RANGE,
                    installed_version=params.proposed_events, inventory="proposed",
                    detail=f"proposed: optional subscriptions require events {OPTIONAL_EVENTS_RANGE}",
                )
        if params.activation and optional:
            if not within(version("maxitor"), OPTIONAL_EVENTS_CORE_RANGE):
                raise ConflictError("core_range", range=OPTIONAL_EVENTS_CORE_RANGE, detail="Optional event delivery requires a supporting core")
            store = cast(PluginRegistryStorageWrapper, connections[REGISTRY])
            active = {e.extension_key: e.version for e in await store.active_extensions()}
            selected = {e.id: e.version for e in store.selected_extensions() or ()}
            for name, versions in (("active", active), ("selected", selected)):
                actual = versions.get("events")
                if not actual or not within(actual, OPTIONAL_EVENTS_RANGE):
                    raise ConflictError(
                        "extension_range" if actual else "extension_missing", extension="events",
                        range=OPTIONAL_EVENTS_RANGE, installed_version=actual, inventory=name, retryable=name == "selected",
                        detail=f"{name}: optional subscriptions require events {OPTIONAL_EVENTS_RANGE}",
                    )
        return {"writers": state["writers"], "affected": affected, "checks": state["checks"]}

    @summary_aspect("Recheck each saved receiver against the same catalog while preserving optional diagnostics")
    async def subscriptions_summary(
        self, params: EventInventoryParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> EventInventoryResult:
        _ = params, box, connections
        writers = cast(tuple[Release, ...], state["writers"])
        diagnostics = list(cast(tuple[SubscriptionReview, ...], state["checks"]))
        try:
            for release in cast(list[PluginVersionCoreEntity], state["affected"]):
                plugin = release.plugin.entity
                if plugin is None:
                    raise ValueError(f"version {release.id}: missing plugin identity")
                bindings: dict[str, dict[str, Any]] = {}
                rules = []
                for ordinal, rule in enumerate(release.event_subscriptions.entities):
                    if rule.ordinal != ordinal:
                        raise ValueError(f"{plugin.passport_id}: inconsistent subscription ordinal {rule.ordinal}")
                    binding = json.loads(rule.receiver_schema)
                    if bindings.setdefault(rule.receiver, binding) != binding:
                        raise ValueError(f"{plugin.passport_id}: conflicting receiver evidence for {rule.receiver}")
                    rules.append({key: value for key, value in rule.declaration().items() if key != "schema"})
                declarations: dict[str, Any] = {"receives": rules} if rules else {}
                for journal in release.event_journals.entities:
                    bindings[journal.receiver] = json.loads(journal.receiver_schema)
                    declarations["journal"] = {"receiver": journal.receiver, "scope": journal.scope}
                if not bindings:
                    continue
                dependencies = [
                    {"id": d.passport_id, "version": d.version_range} for d in release.dependencies.entities
                ]
                optional = [
                    {"id": d.passport_id, "name": d.provider_name, "version": d.version_range, "optional": True}
                    for d in release.optional_dependencies.entities
                ]
                passport = {
                    "id": plugin.passport_id,
                    "name": plugin.name,
                    "version": release.version,
                    "requires": {"maxitor": release.core_range},
                    "dependencies": dependencies + optional,
                    "events": declarations,
                    **({"passport": 6} if optional else {}),
                }
                # The reserved distribution was verified before the immutable release was stored.
                diagnostics.extend(review_subscriptions(passport, bindings, writers, distribution=DISTRIBUTION))
        except (ValueError, LookupError) as error:
            raise ConflictError("event_contract", detail=str(error)) from None
        return EventInventoryResult(diagnostics=tuple(diagnostics))
