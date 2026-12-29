"""Check every affected subscriber through the private binding before publishing a selection."""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Callable
from hashlib import sha256
from typing import Any, Literal, cast
from uuid import UUID

from maxitor.core.extensions.event_intake import (
    INTAKE,
    EventIntakeController,
    IntakeUnavailableError,
    PendingParams,
    PendingResult,
)
from maxitor.core.plugins.actions.plan_event_change_action import (
    PlanEventChangeAction,
    PlanEventChangeParams,
    PlanEventChangeResult,
)
from maxitor.core.plugins.actions.resolve_plugin_connections_action import Selection
from maxitor.core.plugins.event_effect_schema import EventEffectSchema
from maxitor.core.plugins.installer_role import InstallerRole
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY
from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import PluginRegistryStorageWrapper
from maxitor.core.roles import AccountRole
from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID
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


class CheckPendingEventsParams(BaseParams):
    organization: UUID = Field(description="Guarded organization")
    selections: tuple[Selection, ...] = Field(description="Original selection under the caller's role")
    candidate: Selection = Field(description="Exact proposed release and approval")
    operation: Literal["catalog", "install", "retry", "enable", "disable", "grant", "revoke", "switch", "remove"] = Field(
        default="switch", description="Inspect the changing subscriber's whole queue only during a release switch",
    )


class CheckPendingEventsResult(BaseResult):
    requests: tuple[PendingParams, ...] = Field(default=(), repr=False, description="Private requests deferred until after the snapshot")
    blocked: dict[str, int] = Field(default_factory=dict, description="Incompatible inputs by event name")
    pending_events: int = Field(default=0, description="Total distinct positions that cannot continue")
    event_effects: tuple[EventEffectSchema, ...] = Field(default=(), description="Impacts grouped by subscriber and source")
    evidence: tuple[str, ...] = Field(default=(), repr=False, description="Private proof of relevant releases, periods and queues")
    unavailable: bool = Field(default=False, description="A required inspection could not complete")


@meta(description="Check unresolved positions before changing either side of a subscription", domain=PluginsDomain)
@check_roles(AccountRole, InstallerRole)
@connection(PluginRegistryStorageWrapper, key=REGISTRY, description="Caller-owned registry review transaction")
@connection(EventIntakeController, key=INTAKE, description="Read-only private inspection")
@depends(PlanEventChangeAction, mode=UseCase.include, description="Compare the original and proposed effective coverage")
class CheckPendingEventsAction(BaseAction[CheckPendingEventsParams, CheckPendingEventsResult]):
    @result_instance("plan", PlanEventChangeResult, required=True)  # type: ignore[untyped-decorator]
    @result_instance("incomplete", bool, required=True)  # type: ignore[untyped-decorator]
    @result_instance("targets", dict, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Select affected queues and retain an enabled subscriber's independent sources")
    async def targets_aspect(self, params: CheckPendingEventsParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        _ = state
        target = params.candidate
        plan = await box.run(
            PlanEventChangeAction,
            PlanEventChangeParams(organization=params.organization, selections=params.selections,
                                  candidate=target, catalog=params.operation != "switch"),
            {REGISTRY: connections[REGISTRY]},
        )
        targets: dict[str, tuple[str, ...]] = {}
        if params.operation == "switch":
            targets[target.passport_id] = ()
        if params.operation in ("switch", "disable", "revoke", "remove"):
            subscribers = {s.installation: s.passport_id for s in params.selections}
            for period in plan.before.current:
                if str(period.provider) == target.installation:
                    subscriber = subscribers.get(str(period.subscriber))
                    if not subscriber:
                        if params.operation == "remove":
                            return {"plan": plan, "targets": targets, "incomplete": True}
                        raise ValueError("missing optional subscriber")
                    targets[subscriber] = (target.passport_id,)
            for recipient, _ in plan.losses:
                subscriber = subscribers.get(str(recipient))
                if not subscriber:
                    return {"plan": plan, "targets": targets, "incomplete": True}
                targets[subscriber] = (target.passport_id,)
        return {"plan": plan, "targets": targets, "incomplete": False}

    @cast(Callable[[Any], Any], result_instance("plan", PlanEventChangeResult, required=True))
    @cast(Callable[[Any], Any], result_instance("incomplete", bool, required=True))
    @cast(Callable[[Any], Any], result_instance("targets", dict, required=True))
    @cast(Callable[[Any], Any], result_instance("coverage", dict, required=True))
    @regular_aspect("Group surviving declarations and permission periods by affected subscriber")
    async def coverage_aspect(self, params: CheckPendingEventsParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        plan = cast(PlanEventChangeResult, state["plan"])
        targets = cast(dict[str, tuple[str, ...]], state["targets"])
        coverage: dict[str, tuple[list[str], set[UUID]]] = {key: ([], set()) for key in targets}
        for rule in plan.after.rules:
            if rule.subscriber_key in targets and rule.matches:
                declarations, periods = coverage[rule.subscriber_key]
                declarations.append(rule.declaration)
                periods.update(m.period_id for m in rule.matches if m.period_id)
        return {"plan": plan, "incomplete": state["incomplete"], "targets": targets, "coverage": coverage}

    @result_instance("plan", PlanEventChangeResult, required=True)  # type: ignore[untyped-decorator]
    @result_instance("incomplete", bool, required=True)  # type: ignore[untyped-decorator]
    @result_instance("requests", list, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Bind original enabled lifetimes, surviving permission IDs and exact receiver branches")
    async def requests_aspect(self, params: CheckPendingEventsParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        _ = box
        store = cast(PluginRegistryStorageWrapper, connections[REGISTRY])
        plan = cast(PlanEventChangeResult, state["plan"])
        targets = cast(dict[str, tuple[str, ...]], state["targets"])
        coverage = cast(dict[str, tuple[list[str], set[UUID]]], state["coverage"])
        selected = {s.passport_id: s for s in params.selections}
        selected[params.candidate.passport_id] = params.candidate
        requests = []
        incomplete = bool(state["incomplete"])
        for key, writers in sorted(targets.items()):
            member = selected[key]
            if params.operation == "remove" and (member.state != "enabled" or key == params.candidate.passport_id):
                incomplete = True
                continue
            journal = key == JOURNAL_ID
            try:
                period = await store.active_period(params.organization, UUID(member.installation))
                if journal and not member.generation:
                    raise ValueError("journal approval required")
            except ValueError:
                if params.operation != "remove":
                    raise
                incomplete = True
                continue
            declarations = [json.dumps(rule.declaration(), sort_keys=True)
                            for rule in await store.event_rules(member.version_id, None)
                            if not writers or rule.writer_key in writers]
            surviving, periods = coverage[key]
            declarations.extend(surviving)
            optional = tuple(d.passport_id for d in member.needs if d.provider_name and d.passport_id in member.event_writers)
            requests.append(PendingParams(
                organization=params.organization, subscriber=key, since=period.since, rules=tuple(declarations),
                grant=UUID(member.generation) if member.generation else None, journal=journal, writers=writers,
                optional_writers=optional, periods=tuple(sorted(periods)),
            ))
        return {"plan": plan, "requests": requests, "incomplete": incomplete}

    @cast(Callable[[Any], Any], result_instance("plan", PlanEventChangeResult, required=True))
    @cast(Callable[[Any], Any], result_instance("incomplete", bool, required=True))
    @cast(Callable[[Any], Any], result_instance("requests", list, required=True))
    @regular_aspect("Append the departing subscriber's whole queue after requests for surviving recipients")
    async def departing_aspect(self, params: CheckPendingEventsParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        requests = list(cast(list[PendingParams], state["requests"]))
        incomplete = bool(state["incomplete"])
        if params.operation == "remove":
            store = cast(PluginRegistryStorageWrapper, connections[REGISTRY])
            departing = next(s for s in params.selections if s.installation == params.candidate.installation)
            if departing.state == "enabled" and (departing.event_writers or departing.generation):
                try:
                    period = await store.active_period(params.organization, UUID(departing.installation))
                except ValueError:
                    incomplete = True
                else:
                    requests.append(PendingParams(
                        organization=params.organization, subscriber=departing.passport_id, since=period.since, rules=(),
                    ))
        return {"plan": state["plan"], "requests": requests, "incomplete": incomplete}

    @result_instance("plan", PlanEventChangeResult, required=True)  # type: ignore[untyped-decorator]
    @result_instance("deferred", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("answers", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("unavailable", bool, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Inspect each queue once without moving a head or granting a fallback")
    async def inspect_aspect(self, params: CheckPendingEventsParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        _ = box
        if params.operation == "remove":
            return {"plan": state["plan"], "answers": {}, "unavailable": state["incomplete"],
                    "deferred": tuple(cast(list[PendingParams], state["requests"]))}
        intake = cast(EventIntakeController, connections[INTAKE])
        answers = {}
        try:
            for request in cast(list[PendingParams], state["requests"]):
                answers[request.subscriber] = await intake.pending(request)
        except IntakeUnavailableError:
            return {"plan": state["plan"], "answers": {}, "unavailable": True, "deferred": ()}
        return {"plan": state["plan"], "answers": answers, "unavailable": False, "deferred": ()}

    @summary_aspect("Bind append boundaries and private digests while exposing only grouped impact")
    async def pending_summary(self, params: CheckPendingEventsParams, state: BaseState, box: ToolsBox, connections: Connections) -> CheckPendingEventsResult:
        _ = params, box, connections
        plan = cast(PlanEventChangeResult, state["plan"])
        answers = cast(dict[str, PendingResult], state["answers"])
        blocked: Counter[str] = Counter()
        evidence = [sha256(item.model_dump_json().encode()).hexdigest() for item in (plan.before, plan.after)]
        if params.operation == "remove":
            evidence.append(json.dumps(plan.losses, default=str))
        for key, answer in sorted(answers.items()):
            blocked.update(answer.blocked)
            evidence.append(json.dumps([key, answer.boundary, answer.digest]))
        effects = []
        for effect in plan.event_effects:
            response = answers.get(effect.subscriber)
            if response:
                effect = effect.model_copy(update={
                    "affected": response.by_writer.get(effect.writer, 0),
                    "in_flight": response.in_flight.get(effect.writer, 0),
                    "reason": response.reasons.get(effect.writer, effect.reason),
                })
            effects.append(effect)
        return CheckPendingEventsResult(
            requests=cast(tuple[PendingParams, ...], state["deferred"]),
            blocked=dict(blocked), event_effects=tuple(effects), pending_events=blocked.total(),
            evidence=tuple(evidence), unavailable=bool(state["unavailable"]),
        )
