"""Administrator projections of the same organization decision used by live requests."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict, replace
from hmac import compare_digest
from typing import Any, Literal, cast
from uuid import UUID

from maxitor.core.errors import ConflictError
from maxitor.core.extensions.event_intake import INTAKE, EventIntakeController
from maxitor.core.plugins.actions.check_pending_events_action import (
    CheckPendingEventsAction,
    CheckPendingEventsParams,
    CheckPendingEventsResult,
)
from maxitor.core.plugins.actions.read_plugin_access_action import (
    AccessParams,
    LiveAccessResult,
    ReadPluginAccessAction,
)
from maxitor.core.plugins.actions.resolve_plugin_connections_action import (
    ConnectionDecisionResult,
    ConnectionParams,
    ResolvePluginConnectionsAction,
    Selection,
)
from maxitor.core.plugins.actions.resolve_reference_uses_action import (
    ResolveReferenceUsesAction,
    ResolveReferenceUsesParams,
)
from maxitor.core.plugins.event_effect_schema import EventEffectSchema
from maxitor.core.plugins.plugin_tokens import PLUGIN_TOKENS_CONNECTION_KEY, PluginTokensController
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.reference_use_decision import ReferenceUseDecision
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY
from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import PluginRegistryStorageWrapper
from maxitor.core.roles import AccountRole
from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID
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
from aoa.action_machine.model.base_schema import BaseSchema
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class AttachmentSchema(BaseSchema):
    id: str = Field(description="Attachment identity")
    title: str = Field(description="Visible page name")
    parent: str = Field(description="Declared attachment point")
    reason: str = Field(description="Visibility or cause of omission")


class OptionalDependencySchema(BaseSchema):
    consumer: str = Field(description="Declaring passport")
    consumer_title: str = Field(description="Declaring plugin")
    consumer_state: str = Field(description="Consumer selection in this organization")
    provider_state: str = Field(description="Provider selection in this organization")
    consumer_version: str = Field(description="Declaring version")
    provider: str = Field(description="Declared passport")
    provider_title: str = Field(description="Selected provider title or declared name")
    provider_version: str | None = Field(description="Selected release, if present")
    version_range: str = Field(description="Accepted release range")
    reason: str = Field(description="Connection state for the administrator")
    pages: tuple[AttachmentSchema, ...] = Field(description="Independent attachment outcomes")


class ChangeEffectSchema(BaseSchema):
    before: OptionalDependencySchema = Field(description="Current relationship")
    after: OptionalDependencySchema = Field(description="Relationship after activation")


InspectionOperation = Literal["catalog", "install", "enable", "retry", "disable", "grant", "revoke", "remove"]


class InspectParams(BaseParams):
    organization: str = Field(description="Guarded organization")
    offers: tuple[str, ...] = Field(default=(), description="Visible releases not yet selected")
    target: str = Field(default="", description="Exact release for an operation")
    installation_id: UUID | None = Field(default=None, description="Exact installation required for removal")
    operation: InspectionOperation = Field(description="Review purpose")
    confirmation: str | None = Field(
        default=None, description="Absent on preview, supplied or empty on ordinary writes", repr=False
    )


class InspectResult(BaseResult):
    current_reference_uses: tuple[ReferenceUseDecision, ...] = Field(default=(), description="Current uses in the reviewed selection")
    reference_uses: tuple[ReferenceUseDecision, ...] = Field(default=(), description="Proposed protected uses on direct connections")
    original: ConnectionDecisionResult = Field(description="Current graph including independent pages")
    prepared: CheckPendingEventsResult | None = Field(default=None, repr=False, description="Private queue requests for removal")
    proposed: ConnectionDecisionResult = Field(description="Resolved candidate graph")
    releases: tuple[Selection, ...] = Field(description="Internal catalog and selection facts")
    optional: dict[str, tuple[OptionalDependencySchema, ...]] = Field(description="Relationships by release")
    effects: tuple[ChangeEffectSchema, ...] = Field(description="Effects for the addressed plugin only")
    review: str = Field(description="Opaque plan binding", repr=False)
    event_effects: tuple[EventEffectSchema, ...] = Field(description="Subscription changes in both directions")
    pending_events: int = Field(description="Distinct unresolved positions losing access")
    unavailable: bool = Field(description="Required inspection unavailable")
    selections: tuple[Selection, ...] = Field(description="Before selection on the same guarded transaction")
    candidate: Selection | None = Field(description="Exact proposal, absent during catalog listing")


@meta(
    description="Explain and bind optional connections on both sides of a marketplace operation", domain=PluginsDomain
)
@check_roles(AccountRole)
@depends(ResolveReferenceUsesAction, mode=UseCase.extend, description="Check effective uses when a plugin declares references")
@connection(EventIntakeController, key=INTAKE, description="Inspect affected positions in private subscriber queues")
@depends(CheckPendingEventsAction, mode=UseCase.extend, description="Check coverage and pending positions in both directions")
@connection(PluginRegistryStorageWrapper, key=REGISTRY, description="Read the caller's guarded registry")
@connection(
    PluginTokensController, key=PLUGIN_TOKENS_CONNECTION_KEY, description="Bind an exact proposal to its purpose"
)
@depends(
    ReadPluginAccessAction, mode=UseCase.include, description="Read selected releases and exact authorization periods"
)
@depends(ResolvePluginConnectionsAction, mode=UseCase.include, description="Compute activation and page changes")
class InspectPluginChangeAction(BaseAction[InspectParams, InspectResult]):
    """Only the administrator actions supply visible release IDs. Keep catalog data out of service responses."""

    @result_instance("live", LiveAccessResult, required=True)  # type: ignore[untyped-decorator]
    @result_instance("versions", dict, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Read the entire selection and batch load missing offers after applying catalog visibility")
    @context_requires(Ctx.User.user_id)
    async def releases_aspect(self, params: InspectParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView) -> dict[str, Any]:
        _ = state
        store = cast(PluginRegistryStorageWrapper, connections[REGISTRY])
        live = await box.run(
            ReadPluginAccessAction,
            AccessParams(organization=params.organization, account=str(ctx.get(Ctx.User.user_id)), administration=True),
            {REGISTRY: store},
        )
        versions = {item.version_id: item for item in live.selections}
        if params.operation == "remove":
            subject = versions.get(params.target)
            if params.offers or params.confirmation is not None:
                raise ConflictError("stale_review")
            if (not subject or not params.installation_id or subject.installation != str(params.installation_id)
                    or subject.state not in ("enabled", "disabled")):
                raise ConflictError("stale_review")
        missing = set(params.offers) - versions.keys()
        if params.target and params.target not in versions:
            missing.add(params.target)
        if missing:
            for release in await store.releases(sorted(missing)):
                protected = bool(release.event_journals.ids) or bool(
                    release.plugin.entity and release.plugin.entity.passport_id == JOURNAL_ID
                )
                versions[release.id] = replace(
                    Selection.from_release(release, params.organization, protected),
                    state="absent",
                    approved=not protected,
                )
        if missing - versions.keys():
            raise ConflictError("stale_review")
        return {"live": live, "versions": versions}

    @result_instance("versions", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("plans", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("selections", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("candidate", list, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Compare the current decision with the exact proposed activation or withdrawal")
    async def proposal_aspect(self, params: InspectParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        _ = connections
        live = cast(LiveAccessResult, state["live"])
        versions = cast(dict[str, Selection], state["versions"])
        plans = [live.decision]
        candidate = versions.get(params.target)
        if params.operation != "catalog":
            current = versions[params.target]
            candidate = replace(
                current,
                state={"disable": "disabled", "remove": "removing"}.get(params.operation, "enabled"),
                approved=params.operation == "grant" or (current.approved and params.operation != "revoke"),
            )
            proposal = ConnectionParams(
                organization=params.organization,
                selections=live.selections,
                candidate=candidate,
                queue=params.operation in ("install", "retry")
                or (params.operation == "grant" and current.state in ("absent", "failed")),
            )
            plans.append(await box.run(ResolvePluginConnectionsAction, proposal))
        return {"plans": plans, "versions": versions, "selections": live.selections,
                "candidate": [candidate] if candidate else []}

    @result_instance("versions", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("plans", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("candidate", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("selections", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("views", list, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Project each declared edge, including descendants of a hidden attachment")
    async def attachments_aspect(self, params: InspectParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        _ = box, connections
        versions = cast(dict[str, Selection], state["versions"])
        selected = {v.passport_id: v for v in versions.values() if v.state != "absent"}
        views = []
        for index, decision in enumerate(cast(list[ConnectionDecisionResult], state["plans"])):
            if index:
                candidate = cast(list[Selection], state["candidate"])[0]
                selected[candidate.passport_id] = candidate
            reasons = {(e.consumer, e.provider): e.reason for e in decision.connections if e.optional}
            visible = {n.full_name for n in decision.visible}
            rows = {}
            for version in versions.values():
                item = selected.get(version.passport_id, version)
                for need in item.needs:
                    if not need.provider_name:
                        continue
                    peer = selected.get(need.passport_id)
                    title, release, status = (
                        (peer.title, peer.version, peer.state) if peer else (need.provider_name, None, "absent")
                    )
                    key = (item.passport_id, need.passport_id)
                    reason = reasons.get(key, "inactive")
                    branch: set[str] = set()
                    pages = []
                    for node in item.nodes:
                        if node.parent.partition(":")[0] != need.provider_name and node.parent not in branch:
                            continue
                        branch.add(node.full_name)
                        if node.page:
                            outcome = (
                                "visible"
                                if node.full_name in visible
                                else decision.unavailable.get(node.full_name, "hidden")
                            )
                            pages.append(
                                AttachmentSchema(
                                    id=node.full_name,
                                    title=node.title or item.title,
                                    parent=node.parent,
                                    reason=outcome,
                                )
                            )
                    rows[key] = OptionalDependencySchema(
                        consumer=item.passport_id,
                        consumer_title=item.title,
                        consumer_version=item.version,
                        consumer_state=item.state,
                        provider_state=status,
                        provider=need.passport_id,
                        provider_title=title,
                        provider_version=release,
                        version_range=need.version_range,
                        reason=reason,
                        pages=tuple(pages),
                    )
            views.append(rows)
        return {"versions": versions, "plans": state["plans"], "views": views,
                "selections": state["selections"], "candidate": state["candidate"]}

    @result_instance("versions", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("plans", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("rows", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("candidate", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("selections", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("effects", list, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Group visible relationships by release and include downstream changes to attached pages")
    async def effects_aspect(self, params: InspectParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        _ = box, connections
        versions = cast(dict[str, Selection], state["versions"])
        views = cast(list[dict[tuple[str, str], OptionalDependencySchema]], state["views"])
        inactive = ("absent", "failed", "removed") if params.operation == "remove" else ("absent",)
        selected = {item.passport_id for item in versions.values() if item.state not in inactive}
        target = versions[params.target].passport_id if params.target else ""
        effects: list[ChangeEffectSchema] = []
        by_plugin: dict[str, list[OptionalDependencySchema]] = {}
        for key, before in sorted(views[0].items()):
            consumer, provider = key
            by_plugin.setdefault(consumer, []).append(before)
            if consumer in selected:
                by_plugin.setdefault(provider, []).append(before)
            after = views[-1][key]
            if target and (target == consumer or (consumer in selected and (target == provider or before != after))):
                effects.append(ChangeEffectSchema(before=before, after=after))
        rows = {release: tuple(by_plugin.get(item.passport_id, ())) for release, item in versions.items()}
        return {"versions": versions, "plans": state["plans"], "rows": rows, "effects": effects,
                "selections": state["selections"], "candidate": state["candidate"]}

    @result_instance("versions", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("plans", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("rows", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("candidate", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("selections", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("effects", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("references", tuple, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Compare affected reference uses before and after the requested change")
    async def references_aspect(
        self, params: InspectParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        _ = connections
        plans = list(cast(list[ConnectionDecisionResult], state["plans"]))
        candidates = cast(list[Selection], state["candidate"])
        selected = cast(tuple[Selection, ...], state["selections"])
        references: list[tuple[ReferenceUseDecision, ...]] = []
        if candidates:
            candidate = candidates[0]
            if any(item.references.uses for item in (*selected, candidate)):
                groups = [selected]
                if params.operation != "catalog":
                    groups.append((*[item for item in selected if item.passport_id != candidate.passport_id], candidate))
                elif candidate.state == "absent":
                    # An offer describes its own inactive declarations without joining the live selection.
                    groups[0] = (*[item for item in selected if item.passport_id != candidate.passport_id], candidate)
                for group, plan in zip(groups, plans, strict=True):
                    direct = plan
                    if params.operation == "catalog" and candidate.state == "absent":
                        direct = await box.run(ResolvePluginConnectionsAction, ConnectionParams(
                            organization=params.organization, selections=group,
                        ))
                    resolved = await box.run(ResolveReferenceUsesAction, ResolveReferenceUsesParams(
                        organization=params.organization, selections=group, connections=direct.connections,
                        subject=candidate.passport_id,
                    ))
                    references.append(resolved.uses)
                    if params.operation not in ("catalog", "remove") and plan is plans[-1]:
                        blocked = tuple(sorted(set(plan.blocked).union(resolved.blocked)))
                        plans[-1] = plan.model_copy(update={"blocked": blocked})
        return {"versions": state["versions"], "plans": plans, "rows": state["rows"], "effects": state["effects"],
                "selections": selected, "candidate": candidates, "references": tuple(references)}

    @result_instance("versions", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("plans", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("rows", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("candidate", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("selections", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("effects", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("references", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("events", CheckPendingEventsResult, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Check the affected subscriptions before signing or accepting any administrator proof")
    async def events_aspect(self, params: InspectParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        events = CheckPendingEventsResult()
        candidates = cast(list[Selection], state["candidate"])
        if candidates:
            events = await box.run(
                CheckPendingEventsAction,
                CheckPendingEventsParams(
                    organization=UUID(params.organization), selections=cast(tuple[Selection, ...], state["selections"]),
                    candidate=candidates[0], operation=params.operation,
                ),
                {REGISTRY: connections[REGISTRY], INTAKE: connections[INTAKE]},
            )
        if params.operation == "remove" and (not candidates or events.pending_events or events.blocked):
            raise ConflictError("stale_review")
        proposed = cast(list[ConnectionDecisionResult], state["plans"])[-1]
        if params.confirmation is not None and not (proposed.blocked or proposed.cycle):
            if events.unavailable:
                raise ConflictError("events_unavailable", retryable=True)
            if events.pending_events:
                raise ConflictError("pending_events", affected=events.pending_events)
        return {"versions": state["versions"], "plans": state["plans"], "rows": state["rows"],
                "effects": state["effects"], "candidate": candidates,
                "selections": state["selections"], "events": events, "references": state["references"]}

    @cast(Callable[[Any], Any], result_instance("versions", dict, required=True))
    @cast(Callable[[Any], Any], result_instance("plans", list, required=True))
    @cast(Callable[[Any], Any], result_instance("rows", dict, required=True))
    @cast(Callable[[Any], Any], result_instance("effects", list, required=True))
    @cast(Callable[[Any], Any], result_instance("candidate", list, required=True))
    @cast(Callable[[Any], Any], result_instance("selections", tuple, required=True))
    @cast(Callable[[Any], Any], result_instance("events", CheckPendingEventsResult, required=True))
    @cast(Callable[[Any], Any], result_instance("references", tuple, required=True))
    @cast(Callable[[Any], Any], result_instance("proof", str, required=True))
    @cast(Callable[[Any], Any], result_instance("unsafe", bool, required=True))
    @regular_aspect("Seal relevant periods, releases, grants and ordered effects for this administrator and tab")
    @context_requires(Ctx.User.user_id, Ctx.User.session_id, "user.review_tab")
    async def proof_aspect(self, params: InspectParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView) -> dict[str, Any]:
        _ = box
        versions = cast(dict[str, Selection], state["versions"])
        plans = cast(list[ConnectionDecisionResult], state["plans"])
        effects = cast(list[ChangeEffectSchema], state["effects"])
        events = cast(CheckPendingEventsResult, state["events"])
        references = cast(tuple[tuple[ReferenceUseDecision, ...], ...], state["references"])
        unsafe = False
        proof = ""
        if params.target and params.operation != "remove":
            involved = {versions[params.target].passport_id}
            for effect in effects:
                involved.update((effect.before.consumer, effect.before.provider))
            for group in references:
                for use in group:
                    involved.update((use.consumer, use.owner))
            tab = str(ctx.get("user.review_tab"))
            unsafe = bool(plans[-1].blocked or plans[-1].cycle or events.pending_events or events.unavailable)
            if tab and not unsafe:
                facts = [
                    [key, v.installation, v.digest, v.state, v.period.isoformat() if v.period else None, v.generation]
                    for key, v in sorted(versions.items())
                    if v.passport_id in involved
                ]
                proof = cast(PluginTokensController, connections[PLUGIN_TOKENS_CONNECTION_KEY]).change_proof(
                    [
                        str(ctx.get(Ctx.User.user_id)),
                        str(ctx.get(Ctx.User.session_id)),
                        tab,
                        params.organization,
                        params.operation,
                        params.target,
                        facts,
                        [effect.model_dump(mode="json") for effect in effects],
                        events.evidence,
                        *([[asdict(item) for item in group] for group in references] if any(references) else []),
                    ]
                )
        return {"versions": versions, "plans": plans, "rows": state["rows"], "effects": effects,
                "candidate": state["candidate"], "selections": state["selections"], "events": events,
                "references": references, "proof": proof, "unsafe": unsafe}

    @summary_aspect("Reject a stale confirmation before returning the inspected proposal")
    async def inspection_summary(self, params: InspectParams, state: BaseState, box: ToolsBox, connections: Connections) -> InspectResult:
        _ = box, connections
        versions = cast(dict[str, Selection], state["versions"])
        plans = cast(list[ConnectionDecisionResult], state["plans"])
        effects = cast(list[ChangeEffectSchema], state["effects"])
        events = cast(CheckPendingEventsResult, state["events"])
        candidates = cast(list[Selection], state["candidate"])
        references = cast(tuple[tuple[ReferenceUseDecision, ...], ...], state["references"])
        uses = references[-1] if references else ()
        proof = cast(str, state["proof"])
        if params.target:
            unsafe = cast(bool, state["unsafe"])
            needs_proof = bool(effects or events.event_effects or any(references) or params.confirmation)
            if (
                params.confirmation is not None
                and needs_proof
                and not unsafe
                and not (proof and compare_digest(proof, params.confirmation))
            ):
                raise ConflictError("stale_review")
        return InspectResult(
            releases=tuple(versions.values()),
            current_reference_uses=references[0] if references else (),
            reference_uses=uses,
            original=plans[0],
            prepared=events if params.operation == "remove" else None,
            proposed=plans[-1],
            optional=cast(dict[str, tuple[OptionalDependencySchema, ...]], state["rows"]),
            effects=tuple(effects),
            review=proof,
            selections=cast(tuple[Selection, ...], state["selections"]),
            candidate=candidates[0] if candidates else None,
            event_effects=events.event_effects,
            pending_events=events.pending_events,
            unavailable=events.unavailable,
        )
