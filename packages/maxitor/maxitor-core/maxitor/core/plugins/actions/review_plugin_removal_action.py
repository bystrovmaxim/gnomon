"""Review the concrete effects of one removal without changing the selected releases."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal, cast
from uuid import UUID, uuid4

from maxitor.core.errors import ConflictError
from maxitor.core.extensions.event_intake import INTAKE, EventIntakeController, IntakeUnavailableError, PendingResult
from maxitor.core.plugins.actions.check_reference_change_action import (
    CheckReferenceChangeAction,
    CheckReferenceChangeParams,
)
from maxitor.core.plugins.actions.inspect_plugin_change_action import InspectResult
from maxitor.core.plugins.actions.resolve_plugin_connections_action import Selection
from maxitor.core.plugins.event_effect_schema import EventEffectSchema
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.removal_inspection_controller import REMOVAL_INSPECTION, RemovalInspectionController
from maxitor.core.plugins.removal_scope_report import RemovalScopeReport
from maxitor.core.plugins.removal_scope_request import RemovalScopeRequest
from maxitor.core.plugins.tree_builder import visible
from maxitor.core.plugins.verified_removal_release import VerifiedRemovalRelease
from maxitor.core.roles import AccountRole
from pydantic import Field

from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.model.base_schema import BaseSchema
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


@dataclass(frozen=True)
class RequiredConsumer:
    passport_id: str
    title: str
    state: str


@dataclass(frozen=True)
class AffectedPage:
    id: str
    title: str
    owner: str


@dataclass(frozen=True)
class LostCall:
    consumer: str
    provider: str


class RemovalImpactSchema(BaseSchema):
    organization: str = Field(description="Display name of the authenticated organization")
    installation_id: UUID = Field(description="Exact installation under review")
    name: str = Field(description="Exact case-sensitive name required to confirm")
    title: str = Field(description="Plugin title")
    state: str = Field(description="Current installed state")
    required_by: tuple[RequiredConsumer, ...] = Field(description="Every required consumer in passport order")
    lost_calls: tuple[LostCall, ...] = Field(description="Direct optional connections withdrawn by this proposal")
    lost_pages: tuple[AffectedPage, ...] = Field(description="Pages lost by other plugins")
    surviving_pages: tuple[AffectedPage, ...] = Field(description="Independent pages retained by affected plugins")
    storage_status: Literal["verified", "unverified", "unavailable"] = Field(description="Complete scope inspection")
    managed: bool = Field(description="A verified release contains Maxitor-managed storage")
    external: bool = Field(description="A verified release has no managed database")
    storage_notice: str = Field(description="Limit of the operation, including mixed or external storage")
    reference_status: Literal["clear", "in_use", "release_pending", "unverified"] = Field(description="Safe reference summary")
    closing_deliveries: int = Field(ge=0, description="Distinct positions closing for the departing recipient")
    closing_in_flight: int = Field(ge=0, description="Subset awaiting acknowledgement")
    reasons: tuple[str, ...] = Field(description="Every applicable safe refusal in resolution order")


class ReviewPluginRemovalParams(BaseParams):
    organization: UUID = Field(description="Authenticated organization")
    organization_name: str = Field(description="Organization label for the confirmation")
    installation: UUID = Field(description="Selected installation under review")
    operation_id: UUID = Field(default_factory=uuid4, description="Fresh private inspection identity")
    expected_epochs: tuple[tuple[UUID, int], ...] = Field(default=(), description="Admissions acquired for this operation")
    guard_pid: int | None = Field(default=None, gt=0, description="Caller session holding final admission")
    plan: InspectResult = Field(description="Guarded before and after decisions", repr=False)


class ReviewPluginRemovalResult(BaseResult):
    impact: RemovalImpactSchema = Field(description="Safe consequences for the administrator")
    scope: tuple[VerifiedRemovalRelease, ...] = Field(description="Verified release set, private to the core", repr=False)
    participants: tuple[str, ...] = Field(description="Private set of checked reference installation IDs", repr=False)
    deliveries: tuple[tuple[str, str, int, int], ...] = Field(description="Private queue evidence", repr=False)
    pending_events: int = Field(description="Blocked deliveries of continuing recipients")
    event_effects: tuple[EventEffectSchema, ...] = Field(description="Impacts with current pending totals")


@meta(description="Review storage, dependent plugins and outstanding obligations for one installation", domain=PluginsDomain)
@check_roles(AccountRole)
@connection(RemovalInspectionController, key=REMOVAL_INSPECTION, description="Read verified managed copies from the installer")
@connection(EventIntakeController, key=INTAKE, description="Inspect only affected delivery positions")
@depends(CheckReferenceChangeAction, mode=UseCase.extend, description="Verify protection without exposing private objects")
class ReviewPluginRemovalAction(BaseAction[ReviewPluginRemovalParams, ReviewPluginRemovalResult]):
    """All network reads occur after releasing the registry transaction."""

    @result_instance("target", Selection, required=True)  # type: ignore[untyped-decorator]
    @result_instance("impact", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("reasons", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("selected", dict, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Match the target and name every mandatory consumer and disconnected call")
    async def dependencies_aspect(self, params: ReviewPluginRemovalParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        plan = params.plan
        selected = {s.passport_id: s for s in plan.selections}
        candidate = plan.candidate
        if not candidate or candidate.state != "removing" or not plan.prepared:
            raise ConflictError("not_removable")
        target = selected.get(candidate.passport_id)
        if (not target or (target.organization, target.installation) != (str(params.organization), str(params.installation))
                or (target.installation, target.version_id) != (candidate.installation, candidate.version_id)
                or target.state not in ("enabled", "disabled")):
            raise ConflictError("stale_review")
        blockers = tuple(RequiredConsumer(key, selected[key].title, selected[key].state) for key in plan.proposed.blocked)
        calls = tuple(LostCall(e.before.consumer, e.before.provider) for e in plan.effects
                      if e.before.reason == "connected" and e.after.reason != "connected")
        impact = {
            "organization": params.organization_name, "installation_id": params.installation, "name": target.name,
            "title": target.title, "state": target.state, "required_by": blockers, "lost_calls": calls,
        }
        reasons = ["needed_by"] if blockers else []
        if plan.proposed.cycle:
            reasons.append("dependency_cycle")
        return {"target": target, "selected": selected, "impact": impact, "reasons": reasons}

    @result_instance("target", Selection, required=True)  # type: ignore[untyped-decorator]
    @result_instance("impact", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("reasons", list, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Distinguish lost attachments from surviving pages of the same affected plugins")
    async def pages_aspect(self, params: ReviewPluginRemovalParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        plan = params.plan
        target = cast(Selection, state["target"])
        selected = cast(dict[str, Selection], state["selected"])
        roles = frozenset(("member", "administrator"))
        after = {n.full_name for n in visible(plan.proposed.visible, roles)}
        pages = [AffectedPage(n.full_name, n.title or n.full_name, n.owner)
                 for n in visible(plan.original.visible, roles) if n.page and n.owner not in (target.name, "core")]
        lost = tuple(page for page in pages if page.id not in after)
        affected = {page.owner for page in lost}
        affected.update(selected[e.before.consumer].name for e in plan.effects if e.before.consumer != target.passport_id)
        kept = tuple(page for page in pages if page.id in after and page.owner in affected)
        impact = {**cast(dict[str, Any], state["impact"]), "lost_pages": lost, "surviving_pages": kept}
        return {"target": target, "impact": impact, "reasons": state["reasons"]}

    @result_instance("target", Selection, required=True)  # type: ignore[untyped-decorator]
    @result_instance("impact", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("scope", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("reasons", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("observation", RemovalScopeReport, required=False)  # type: ignore[untyped-decorator]
    @regular_aspect("Require a complete scope including the selected package and describe the storage boundary")
    async def storage_aspect(self, params: ReviewPluginRemovalParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        inspector = cast(RemovalInspectionController, connections[REMOVAL_INSPECTION])
        target = cast(Selection, state["target"])
        participants: tuple[UUID, ...] = ()
        if any(s.references.version for s in params.plan.selections):
            expected = await box.run(CheckReferenceChangeAction, CheckReferenceChangeParams(
                organization=params.organization, operation="remove", selections=params.plan.selections,
                candidate=params.plan.candidate,
            ))
            participants = tuple(UUID(key) for key in expected.participants)
        request = RemovalScopeRequest(
            organization=params.organization, installation=params.installation, release=UUID(target.version_id),
            operation_id=params.operation_id, participants=participants, guard_pid=params.guard_pid,
            expected_epochs=params.expected_epochs,
        )
        answer = await inspector.inspect(request)
        reasons = list(cast(list[str], state["reasons"]))
        scope: tuple[VerifiedRemovalRelease, ...] = ()
        if answer is None:
            storage_status = "unavailable"
            reasons.append("storage_unavailable")
        elif (not answer.verified or answer.operation_id != request.operation_id
              or len({s.release for s in answer.releases}) != len(answer.releases)
              or not any(s.release == request.release and s.wheel_digest == target.digest for s in answer.releases)):
            storage_status = "unverified"
            reasons.append("storage_unverified")
        else:
            storage_status = "verified"
            scope = answer.releases
            if not answer.worker_ready:
                reasons.append("removal_unavailable")
        managed = any(r.managed for r in scope)
        external = any(not r.managed for r in scope)
        notice = (
            "Only data managed by Maxitor for this installation is erased, including drafts and revisions in all versions."
            if managed else "This installation has no Maxitor-managed data." if scope else "Storage coverage is unknown."
        )
        notice += " Backups are untouched. The plugin owner handles external data."
        notice += " Removal becomes permanent when Maxitor accepts your confirmation."
        impact = {**cast(dict[str, Any], state["impact"]), "storage_status": storage_status,
                  "managed": managed, "external": external, "storage_notice": notice}
        return {"target": target, "impact": impact, "scope": scope, "reasons": reasons,
                "observation": answer if scope else None}

    @result_instance("target", Selection, required=True)  # type: ignore[untyped-decorator]
    @result_instance("impact", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("scope", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("reasons", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("participants", tuple, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Keep protected objects private and refuse missing participant evidence")
    async def references_aspect(self, params: ReviewPluginRemovalParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        reasons = list(cast(list[str], state["reasons"]))
        answer = cast(RemovalScopeReport | None, state["observation"])
        participants: tuple[str, ...] = ()
        status = "clear"
        if any(s.references.version for s in params.plan.selections):
            protection = await box.run(CheckReferenceChangeAction, CheckReferenceChangeParams(
                organization=params.organization, operation="remove", selections=params.plan.selections,
                candidate=params.plan.candidate, operation_id=params.operation_id,
                inventories=answer.inventories if answer else (), epochs=answer.epochs if answer else (),
            ))
            participants = protection.participants
            if params.expected_epochs and (not answer or not set(params.expected_epochs) <= set(answer.epochs)):
                status = "unverified"
                reasons.append("reference_unverified")
            elif not protection.allowed:
                status = {"reference_in_use": "in_use", "reference_release_pending": "release_pending"}.get(
                    protection.reason, "unverified"
                )
                reasons.append("reference_" + status)
        impact = {**cast(dict[str, Any], state["impact"]), "reference_status": status}
        return {"target": state["target"], "impact": impact, "scope": state["scope"], "reasons": reasons,
                "participants": participants}

    @summary_aspect("Separate continuing subscribers' blockers from work that would close with the recipient")
    async def delivery_summary(self, params: ReviewPluginRemovalParams, state: BaseState, box: ToolsBox, connections: Connections) -> ReviewPluginRemovalResult:
        reasons = list(cast(list[str], state["reasons"]))
        target = cast(Selection, state["target"])
        intake = cast(EventIntakeController, connections[INTAKE])
        events = params.plan.prepared
        if events is None:
            raise ConflictError("stale_review")
        closing = in_flight = pending = 0
        answers: dict[str, PendingResult] = {}
        evidence = []
        unavailable = events.unavailable
        for request in events.requests:
            try:
                answer = await intake.pending(request)
            except IntakeUnavailableError:
                unavailable = True
                continue
            total = sum(answer.blocked.values())
            attempts = sum(answer.in_flight.values())
            unexpected = request.organization != params.organization or request.subscriber in answers
            incomplete = sum(answer.by_writer.values()) != total or (total and not answer.digest)
            if (unexpected or incomplete
                    or any(v > answer.by_writer.get(k, 0) for k, v in answer.in_flight.items())
                    or any(v < 0 for v in (*answer.blocked.values(), *answer.by_writer.values(), *answer.in_flight.values()))):
                unavailable = True
                continue
            answers[request.subscriber] = answer
            evidence.append((request.subscriber, answer.digest, total, attempts))
            if request.subscriber == target.passport_id:
                closing, in_flight = total, attempts
            else:
                pending += total
        effects = []
        for effect in events.event_effects:
            result = answers.get(effect.subscriber)
            if result:
                effect = effect.model_copy(update={
                    "affected": result.by_writer.get(effect.writer, 0), "in_flight": result.in_flight.get(effect.writer, 0),
                    "reason": result.reasons.get(effect.writer, effect.reason),
                })
            effects.append(effect)
        if pending:
            reasons.append("pending_events")
        if unavailable:
            reasons.append("events_unavailable")
        return ReviewPluginRemovalResult(
            impact=RemovalImpactSchema(
                **cast(dict[str, Any], state["impact"]), closing_deliveries=closing, closing_in_flight=in_flight,
                reasons=tuple(reasons),
            ),
            scope=cast(tuple[VerifiedRemovalRelease, ...], state["scope"]), deliveries=tuple(evidence),
            participants=cast(tuple[str, ...], state["participants"]),
            pending_events=pending, event_effects=tuple(effects),
        )
