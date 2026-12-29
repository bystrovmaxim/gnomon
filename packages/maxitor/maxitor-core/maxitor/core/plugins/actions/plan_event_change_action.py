"""Compare the same direct subscriptions at review, deployment and selection commit."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime
from typing import Any, cast
from uuid import UUID

from maxitor.core.plugins.actions.resolve_event_subscriptions_action import (
    EventSubscriptionsParams,
    EventSubscriptionsResult,
    ResolveEventSubscriptionsAction,
)
from maxitor.core.plugins.actions.resolve_plugin_connections_action import Selection
from maxitor.core.plugins.event_effect_schema import EventEffectSchema
from maxitor.core.plugins.installer_role import InstallerRole
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY
from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import PluginRegistryStorageWrapper
from maxitor.core.plugins.subscription_schema import SubscriptionSchema
from maxitor.core.roles import AccountRole
from pydantic import Field

from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class PlanEventChangeParams(BaseParams):
    organization: UUID = Field(description="Organization guarded by the calling action")
    selections: tuple[Selection, ...] = Field(description="Reviewed selection before substitution")
    candidate: Selection = Field(description="One exact replacement or state change with approval evidence")
    at: datetime | None = Field(default=None, description="Original queued review instant, otherwise current")
    catalog: bool = Field(default=False, description="Explain missing sources using only visible catalog entries")


class PlanEventChangeResult(BaseResult):
    losses: tuple[tuple[UUID, UUID], ...] = Field(
        default=(), description="Continuing recipients and unresolved prior authorization periods",
    )
    before: EventSubscriptionsResult = Field(description="Original grants and rule outcomes")
    after: EventSubscriptionsResult = Field(description="Proposed grants and rule outcomes")
    event_effects: tuple[EventEffectSchema, ...] = Field(description="Current and proposed scopes by direct pair")


@meta(description="Compare coverage on both sides of one organization change", domain=PluginsDomain)
@check_roles(AccountRole, InstallerRole)
@connection(PluginRegistryStorageWrapper, key=REGISTRY, description="Contracts and periods on the caller's snapshot")
@depends(ResolveEventSubscriptionsAction, mode=UseCase.extend, description="Compare old and proposed effective rules")
class PlanEventChangeAction(BaseAction[PlanEventChangeParams, PlanEventChangeResult]):
    @result_instance("pairs", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("groups", tuple, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Restrict both snapshots to optional event edges involving the changed package")
    async def endpoints_aspect(self, params: PlanEventChangeParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        _ = state, box, connections
        target = params.candidate
        focus = target.passport_id
        pairs = set()
        for item in (*params.selections, target):
            if item.organization != str(params.organization):
                raise ValueError("foreign event selection")
            for dep in item.needs:
                pair = (item.passport_id, dep.passport_id)
                if dep.provider_name and dep.passport_id in item.event_writers and focus in pair:
                    pairs.add(pair)
        members = {key for pair in pairs for key in pair}
        current = {s.passport_id: s for s in params.selections if s.passport_id in members}
        # A release on review has no installation yet. Its preview cannot allocate a period.
        if not target.installation:
            target = replace(target, installation=str(UUID(int=0)))
        current.setdefault(focus, replace(target, state="absent"))
        return {"pairs": tuple(sorted(pairs)), "groups": (current, {**current, focus: target})}

    @result_instance("pairs", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("groups", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("snapshots", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("visible", set, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Recompute both snapshots with the same release and permission checks")
    async def snapshots_aspect(self, params: PlanEventChangeParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        groups = cast(tuple[dict[str, Selection], ...], state["groups"])
        snapshots = []
        for selected in groups:
            if not state["pairs"]:
                snapshots.append(EventSubscriptionsResult(rules=(), current=()))
                continue
            result = await box.run(ResolveEventSubscriptionsAction, EventSubscriptionsParams(
                organization=params.organization, focus=params.candidate.passport_id,
                selections=tuple(selected.values()), at=params.at,
            ), connections)
            snapshots.append(result)
        visible: set[str] = set()
        missing = {r.writer for snapshot in snapshots for r in snapshot.rules if not r.provider_release}
        if missing and params.catalog:
            store = cast(PluginRegistryStorageWrapper, connections[REGISTRY])
            visible = {p.passport_id for p in await store.visible_event_writers(params.organization, sorted(missing))}
        return {"pairs": state["pairs"], "groups": groups, "snapshots": snapshots, "visible": visible}

    @result_instance("pairs", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("groups", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("snapshots", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("views", list, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Describe actual and prospective matches without exporting internal period identities")
    async def views_aspect(self, params: PlanEventChangeParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        _ = box, connections
        visible = cast(set[str], state["visible"])
        views = []
        for proposed, snapshot in enumerate(cast(list[EventSubscriptionsResult], state["snapshots"])):
            view: dict[tuple[str, str], list[SubscriptionSchema]] = {}
            for rule in snapshot.rules:
                status = {"connected": "active", "incompatible": "incompatible", "revoked": "revoked"}.get(rule.reason, "inactive")
                reason = rule.detail or rule.reason
                if not rule.provider_release and params.catalog:
                    status, reason = ("inactive", "uninstalled") if rule.writer in visible else ("pending", "verification_pending")
                triples = {f"{m.event_name}/{m.channel}/{m.level}": m.started_at
                           for m in rule.matches if proposed or m.period_id}
                if status == "active" and not triples:
                    status, reason = "inactive", "not_authorized"
                scope = SubscriptionSchema.filters(json.loads(rule.declaration))
                view.setdefault((rule.subscriber_key, rule.writer), []).append(SubscriptionSchema(
                    **scope, writer=rule.writer, receiver=rule.receiver, ordinal=rule.ordinal, optional=True,
                    status=status, reason=reason, matches=sorted(triples),
                    starts={k: start for k, start in triples.items() if start is not None},
                ))
            views.append(view)
        return {"pairs": state["pairs"], "groups": state["groups"], "snapshots": state["snapshots"], "views": views}

    @summary_aspect("Keep dependency kind distinct from receiver compatibility in both directions")
    async def effects_summary(self, params: PlanEventChangeParams, state: BaseState, box: ToolsBox, connections: Connections) -> PlanEventChangeResult:
        _ = params, box, connections
        before, after = cast(list[EventSubscriptionsResult], state["snapshots"])
        old, new = cast(list[dict[tuple[str, str], list[SubscriptionSchema]]], state["views"])
        groups = cast(tuple[dict[str, Selection], ...], state["groups"])
        effects = []
        for pair in cast(tuple[tuple[str, str], ...], state["pairs"]):
            subscriber, writer = pair
            kinds = []
            for selected in groups:
                item = selected[subscriber]
                optional = {d.passport_id for d in item.needs if d.provider_name}
                kind = "optional" if writer in optional else "required"
                kinds.append(kind if writer in item.event_writers else "none")
            reason = "dependency_kind_changed" if kinds[0] != kinds[1] else ""
            if not reason and new.get(pair):
                reason = new[pair][0].reason
            effects.append(EventEffectSchema(
                writer=writer, subscriber=subscriber, before_kind=kinds[0], after_kind=kinds[1],
                before=tuple(old.get(pair, ())), after=tuple(new.get(pair, ())), reason=reason,
            ))
        losses: list[tuple[UUID, UUID]] = []
        if params.candidate.state == "removing":
            store = cast(PluginRegistryStorageWrapper, connections[REGISTRY])
            identity = UUID(params.candidate.installation)
            for period in await store.removal_event_losses(params.organization, identity):
                if period.organization_id != params.organization:
                    raise ValueError("foreign removal period")
                if (period.provider.id == str(identity) and period.subscriber.id != str(identity)
                        and period.revoked_at is not None and period.reconciled_at is None):
                    losses.append((UUID(str(period.subscriber.id)), period.id))
        return PlanEventChangeResult(
            before=before, after=after, event_effects=tuple(effects), losses=tuple(sorted(losses)),
        )
