"""Resolve reviewed optional subscriptions against one guarded organization selection."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime
from hashlib import sha256
from typing import Any, cast
from uuid import UUID

from maxitor.core.extensions.core_extension_role import CoreExtensionRole
from maxitor.core.plugins.actions.administrator import fits_core
from maxitor.core.plugins.actions.resolve_plugin_connections_action import (
    ConnectionParams,
    Dependency,
    ResolvePluginConnectionsAction,
    Selection,
)
from maxitor.core.plugins.entities import OrganizationPluginCoreEntity, PluginVersionCoreEntity
from maxitor.core.plugins.event_authority_role import EventAuthorityRole
from maxitor.core.plugins.event_match import EventMatch
from maxitor.core.plugins.event_rule_decision import EventRuleDecision
from maxitor.core.plugins.event_scope import EventScope
from maxitor.core.plugins.installer_role import InstallerRole
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY
from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import PluginRegistryStorageWrapper
from maxitor.core.roles import AccountRole, EventWriterRole
from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID
from maxitor_plugin_sdk.events.release import Release
from maxitor_plugin_sdk.events.subscription import review_optional_rule
from pydantic import Field

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.context.ctx_constants import Ctx
from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class EventSubscriptionsParams(BaseParams):
    organization: UUID = Field(description="Organization protected by the caller's lifecycle guard")
    writer: str | None = Field(default=None, description="Authenticated writer passport for a scoped intake read")
    subscriber: UUID | None = Field(default=None, description="Restrict to one subscriber installation")
    selections: tuple[Selection, ...] = Field(default=(), description="Authorized #142 snapshot for a lifecycle proposal")
    focus: str = Field(default="", description="Only edges touching this changed package in a proposal")
    at: datetime | None = Field(default=None, description="Installation review instant for historical coverage")
    attempt: UUID | None = Field(default=None, description="Installation attempt for the installer approval view")
    started: datetime | None = Field(default=None, description="Opening instant of that installation attempt")


class EventSubscriptionsResult(BaseResult):
    rules: tuple[EventRuleDecision, ...] = Field(description="One decision for each optional subscription in scope")
    current: tuple[EventMatch, ...] = Field(description="Open periods, including matches lost by a planned change")


@meta(description="Resolve direct optional event subscriptions in one organization", domain=PluginsDomain)
@check_roles(AccountRole, InstallerRole, CoreExtensionRole, EventAuthorityRole, EventWriterRole)
@connection(PluginRegistryStorageWrapper, key=REGISTRY, description="Selected versions and effective period history")
@depends(ResolvePluginConnectionsAction, mode=UseCase.include, description="Check direct connections independently of pages")
class ResolveEventSubscriptionsAction(BaseAction[EventSubscriptionsParams, EventSubscriptionsResult]):
    """A read never acquires a period or clears an earlier access loss."""

    @result_instance("links", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("approved", set, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Bind protected installations to the exact selected release and current approval")
    @context_requires(Ctx.User.roles)
    async def approvals_aspect(self, params: EventSubscriptionsParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView) -> dict[str, Any]:
        _ = state, box
        store = cast(PluginRegistryStorageWrapper, connections[REGISTRY])
        if params.focus:
            if not {AccountRole, InstallerRole}.intersection(ctx.get(Ctx.User.roles)):
                raise ValueError("only a guarded lifecycle review can propose releases")
            return {"links": [], "approved": set()}
        links = await store.event_links(params.organization, params.writer, params.subscriber)
        protected = set()
        approved = set()
        for row, release in links:
            plugin = release.plugin.entity
            if (not plugin or row.organization_id != str(params.organization)
                    or row.plugin_id != plugin.id or row.plugin_version_id != release.id):
                raise ValueError("inconsistent event selection")
            if release.event_journals.ids or plugin.passport_id == JOURNAL_ID:
                protected.add((row.id, release.id, release.sha256))
            else:
                approved.add((row.id, release.id))
        if protected and InstallerRole in ctx.get(Ctx.User.roles):
            if not params.attempt or not params.started:
                raise ValueError("missing installation approval evidence")
            facts = await store.approval_facts(str(params.organization), str(params.attempt), params.started, "approved_now")
            approved.update((r.id, r.plugin_version_id) for r in facts if r.organization_id == str(params.organization))
        elif protected:
            grant = await store.journal_access(str(params.organization))
            if grant and grant.organization_id == params.organization:
                key = (str(grant.organization_plugin.id), str(grant.plugin_version.id))
                if (*key, grant.wheel_digest) in protected:
                    approved.add(key)
        return {"links": links, "approved": approved}

    @result_instance("links", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("approved", set, required=True)  # type: ignore[untyped-decorator]
    @result_instance("versions", dict, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Pin the reviewed releases of the proposed direct endpoints, including an uninstalled candidate")
    async def proposal_aspect(self, params: EventSubscriptionsParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        _ = box
        versions = {}
        if params.focus:
            store = cast(PluginRegistryStorageWrapper, connections[REGISTRY])
            expected = {s.version_id: s for s in params.selections}
            if len(expected) != len(params.selections) or any(s.organization != str(params.organization) for s in params.selections):
                raise ValueError("invalid event proposal")
            for release in await store.event_versions(sorted(expected)):
                plugin = release.plugin.entity
                member = expected.get(release.id)
                if not plugin or not member or (
                    (plugin.passport_id, plugin.name, release.version, release.sha256)
                    != (member.passport_id, member.name, member.version, member.digest)
                ):
                    raise ValueError("event proposal release changed")
                versions[member.passport_id] = release
            if len(versions) != len(expected):
                raise ValueError("missing event proposal release")
        return {"links": state["links"], "approved": state["approved"], "versions": versions}

    @result_instance("releases", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("selected", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("edges", dict, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Resolve direct identities and both enablements without consulting navigation or processes")
    async def connections_aspect(self, params: EventSubscriptionsParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        _ = connections
        links = cast(list[tuple[OrganizationPluginCoreEntity, PluginVersionCoreEntity]], state["links"])
        approved = cast(set[tuple[str, str]], state["approved"])
        releases = cast(dict[str, PluginVersionCoreEntity], state["versions"])
        selected = {s.passport_id: replace(s, nodes=()) for s in params.selections} if params.focus else {}
        for row, release in links:
            plugin = release.plugin.entity
            if not plugin or plugin.passport_id in selected:
                raise ValueError("ambiguous event participant")
            releases[plugin.passport_id] = release
            required = tuple(Dependency(d.passport_id, d.version_range) for d in release.dependencies.entities)
            optional = tuple(Dependency(d.passport_id, d.version_range, d.provider_name)
                             for d in release.optional_dependencies.entities)
            selected[plugin.passport_id] = Selection(
                organization=row.organization_id, installation=row.id, passport_id=plugin.passport_id, name=plugin.name,
                version_id=release.id, version=release.version, digest=release.sha256, state=row.state.current_state,
                compatible=release.state.current_state == "active" and fits_core(release.core_range),
                approved=(row.id, release.id) in approved, needs=required + optional,
            )
        decision = await box.run(ResolvePluginConnectionsAction, ConnectionParams(
            organization=str(params.organization), selections=tuple(selected.values()),
        ))
        edges = {(e.consumer, e.provider): e.reason for e in decision.connections if e.optional}
        return {"selected": selected, "releases": releases, "edges": edges}

    @result_instance("releases", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("selected", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("edges", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("writers", dict, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Verify payload digests and enumerate only real public offers of each selected writer")
    async def contracts_aspect(self, params: EventSubscriptionsParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        _ = box, connections
        selected = cast(dict[str, Selection], state["selected"])
        releases = cast(dict[str, PluginVersionCoreEntity], state["releases"])
        edges = cast(dict[tuple[str, str], str], state["edges"])
        writers = {}
        for key in {writer for (_, writer), reason in edges.items() if reason == "connected"}:
            if params.writer is not None and key != params.writer:
                continue
            version = releases[key]
            events = {}
            for item in version.event_types.entities:
                if sha256(item.payload_schema.encode()).hexdigest() != item.schema_digest:
                    raise ValueError(f"{key}:{item.name}: payload schema digest mismatch")
                if item.offers.ids:
                    name = f"{key}:{item.name}"
                    events[name] = {
                        "qualified_name": name, "organization": "address", "payload": json.loads(item.payload_schema),
                        "pairs": [{"channel": o.channel.id, "level": o.level.id} for o in item.offers.entities],
                    }
            writers[key] = Release.of(
                {"producer": key, "version": version.version, "events": events, "capture": bool(version.event_captures.ids)},
                version.sha256, short_name=selected[key].name,
            )
        return {"releases": releases, "selected": selected, "edges": edges, "writers": writers}

    @result_instance("releases", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("selected", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("edges", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("writers", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("current", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("revoked", tuple, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Keep only current periods and the latest unsuperseded losses")
    async def periods_aspect(self, params: EventSubscriptionsParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        _ = box
        store = cast(PluginRegistryStorageWrapper, connections[REGISTRY])
        current: list[EventMatch] = []
        revoked: list[EventMatch] = []
        endpoint = None
        if params.focus:
            selected = cast(dict[str, Selection], state["selected"])
            endpoint = UUID(selected[params.focus].installation)
        for period in await store.event_periods(params.organization, params.writer, params.subscriber, endpoint=endpoint, at=params.at):
            scope = EventScope.from_period(period)
            if period.organization_id != params.organization or (params.subscriber and scope.subscriber != params.subscriber):
                raise ValueError("foreign event period")
            match = EventMatch(scope.subscriber, scope.provider, scope.event_name, scope.channel,
                               scope.level, scope.full_input, period.id, period.started_at)
            if period.ended_at is None or (params.at is not None and period.ended_at > params.at):
                current.append(match)
            elif period.revoked_at is not None:
                revoked.append(match)
        return {"releases": state["releases"], "selected": state["selected"], "edges": state["edges"],
                "writers": state["writers"], "current": tuple(current), "revoked": tuple(revoked)}

    @result_instance("rules", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("current", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("revoked", tuple, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Compare each whole rule against its selected release before enumerating matches")
    async def rules_aspect(self, params: EventSubscriptionsParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        _ = box, connections
        selected = cast(dict[str, Selection], state["selected"])
        releases = cast(dict[str, PluginVersionCoreEntity], state["releases"])
        edges = cast(dict[tuple[str, str], str], state["edges"])
        writers = cast(dict[str, Release], state["writers"])
        rules = []
        for key, version in releases.items():
            subscriber = UUID(selected[key].installation)
            if params.subscriber and params.subscriber != subscriber:
                continue
            optional = {d.passport_id: d for d in version.optional_dependencies.entities}
            for rule in version.event_subscriptions.entities:
                writer = rule.writer_key
                if params.focus and params.focus not in (writer, key):
                    continue
                if writer not in optional or (params.writer is not None and params.writer != writer):
                    continue
                provider = selected.get(writer)
                reason = edges.get((key, writer), "missing")
                matches = []
                detail = ""
                if reason == "connected" and provider:
                    dep = optional[writer]
                    review = review_optional_rule(
                        rule.ordinal, rule.declaration(),
                        {"optional": True, "id": writer, "name": dep.provider_name, "version": dep.version_range},
                        json.loads(rule.receiver_schema), selected[key].name, writers[writer],
                    )
                    if review.status != "compatible":
                        reason, detail = review.status, review.reason
                    for name, channel, level in review.matches:
                        matches.append(EventMatch(
                            subscriber, UUID(provider.installation), name, channel, level, rule.any_event, None, None,
                        ))
                rules.append(EventRuleDecision(
                    subscriber, version.id, writer, rule.ordinal, rule.receiver,
                    provider.version_id if provider else "", provider.digest if provider else "",
                    reason, detail, tuple(matches), (), key, json.dumps(rule.declaration(), sort_keys=True),
                ))
        return {"rules": tuple(rules), "current": state["current"], "revoked": state["revoked"]}

    @summary_aspect("Retain uninterrupted starts while excluding every scope awaiting fresh authorization")
    async def decisions_summary(self, params: EventSubscriptionsParams, state: BaseState, box: ToolsBox, connections: Connections) -> EventSubscriptionsResult:
        _ = params, box, connections
        current = {m.scope: m for m in cast(tuple[EventMatch, ...], state["current"])}
        revoked = {m.scope: m for m in cast(tuple[EventMatch, ...], state["revoked"])}
        decisions = []
        for rule in cast(tuple[EventRuleDecision, ...], state["rules"]):
            matches = tuple(current.get(m.scope, m) for m in rule.matches if m.scope not in revoked)
            losses = tuple(revoked[m.scope] for m in rule.matches if m.scope in revoked)
            reason = "revoked" if losses and not matches else rule.reason
            decisions.append(replace(rule, reason=reason, matches=matches, revoked=losses))
        return EventSubscriptionsResult(rules=tuple(decisions), current=tuple(current.values()))
