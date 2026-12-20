"""Read the transaction owner's facts and compare both sides of a proposed plugin lifecycle change."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any, Literal, cast
from uuid import UUID

from maxitor.core.plugins.actions.plan_event_change_action import (
    PlanEventChangeAction,
    PlanEventChangeParams,
    PlanEventChangeResult,
)
from maxitor.core.plugins.actions.resolve_plugin_connections_action import (
    Connection,
    ConnectionDecisionResult,
    ConnectionParams,
    ResolvePluginConnectionsAction,
    Selection,
)
from maxitor.core.plugins.actions.resolve_reference_uses_action import (
    ResolveReferenceUsesAction,
    ResolveReferenceUsesParams,
)
from maxitor.core.plugins.entities import OrganizationPluginCoreEntity
from maxitor.core.plugins.event_effect_schema import EventEffectSchema
from maxitor.core.plugins.installer_role import InstallerRole
from maxitor.core.plugins.peer_approval import PeerApproval
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.reference_use_decision import ReferenceUseDecision
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY
from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import PluginRegistryStorageWrapper
from maxitor.core.roles import AccountRole
from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID
from maxitor_plugin_sdk.references import ReferenceDeclarations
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


class ReviewChangeParams(BaseParams):
    organization: str = Field(description="Locked organization")
    version: str = Field(description="Exact candidate release")
    installation: str = Field(description="Selected or proposed installation")
    mode: Literal["queue", "enable", "disable", "grant", "revoke", "install", "switch"] = Field(
        description="Lifecycle proposal"
    )
    generation: str | None = Field(default=None, description="Core-authorized approval for a protected handover")
    peer_approval: PeerApproval | None = Field(default=None, repr=False, description="Current core approval of a peer")
    wheel_digest: str | None = Field(default=None, description="Verified digest at deployment")
    wheel_references: ReferenceDeclarations | None = Field(default=None, description="Declarations in that exact wheel")


@dataclass(frozen=True)
class Effects:
    """Only facts involved in this proposal. Keep full selection times even when a version returns."""

    members: tuple[Selection, ...]
    edges: tuple[Connection, ...]
    pages: tuple[tuple[str, tuple[str, ...]], ...]
    unavailable: tuple[tuple[str, str], ...]
    reference_uses: tuple[ReferenceUseDecision, ...] = ()


class ReviewChangeResult(BaseResult):
    reference_uses: tuple[ReferenceUseDecision, ...] = Field(default=(), description="Proposed protected uses on direct connections")
    proposed: ConnectionDecisionResult = Field(description="Final proposed organization decision")
    effects: tuple[Effects, ...] = Field(description="Reviewed effects before and after substitution")
    selections: tuple[Selection, ...] = Field(description="Exact selections under review, before the change")
    candidate: Selection = Field(description="Replacement carrying the approved generation and installation")
    event_effects: tuple[EventEffectSchema, ...] = Field(description="Reviewed event changes in both directions")


@meta(
    description="Compare the exact organization selection and related connections under the lifecycle guard",
    domain=PluginsDomain,
)
@check_roles(AccountRole, InstallerRole)
@depends(ResolveReferenceUsesAction, mode=UseCase.extend, description="Check both directions when a plugin declares references")
@depends(PlanEventChangeAction, mode=UseCase.include, description="Compare installation-time and final subscriptions")
@depends(
    ResolvePluginConnectionsAction,
    mode=UseCase.include,
    description="Check each proposal and the original reviewed graph",
)
@connection(PluginRegistryStorageWrapper, key=REGISTRY, description="Read only the caller's registry transaction")
class ReviewPluginChangeAction(BaseAction[ReviewChangeParams, ReviewChangeResult]):
    """The queued attempt owns its review boundary. Handover keeps the calculation in the action state."""

    @result_instance("snapshots", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("started", list, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Read exact selections and the opening period of a pending attempt")
    async def periods_aspect(
        self, params: ReviewChangeParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        _ = state, box
        store = cast(PluginRegistryStorageWrapper, connections[REGISTRY])
        current = await store.selections(params.organization)
        snapshots = [current]
        started = []
        if params.mode == "install":
            attempts = [
                r
                for r in current
                if r.id == params.installation
                and r.plugin_version_id == params.version
                and r.state.current_state == "installing"
            ]
            if len(attempts) != 1 or not attempts[0].is_field_loaded("created_at"):
                raise ValueError("missing installation period")
            start = attempts[0].updated_at or attempts[0].created_at
            started.append(start)
            earlier = await store.selections(params.organization, start)
            if not any(
                r.id == params.installation
                and r.plugin_version_id == params.version
                and r.is_field_loaded("created_at")
                and (r.updated_at or r.created_at) == start
                and r.state.current_state == "installing"
                for r in earlier
            ):
                raise ValueError("missing installation review")
            snapshots.insert(0, earlier)
        return {"snapshots": snapshots, "started": started}

    @result_instance("snapshots", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("templates", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("protected", set, required=True)  # type: ignore[untyped-decorator]
    @result_instance("started", list, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Bind immutable release declarations and ordered nodes to their owners")
    async def releases_aspect(
        self, params: ReviewChangeParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        _ = box
        store = cast(PluginRegistryStorageWrapper, connections[REGISTRY])
        snapshots = cast(list[list[OrganizationPluginCoreEntity]], state["snapshots"])
        rows = [item for snapshot in snapshots for item in snapshot]
        if any(item.organization_id != params.organization for item in rows):
            raise ValueError("selection outside the requested organization")
        keys = {item.plugin_version_id for item in rows} | {params.version}
        releases = {v.id: v for v in await store.releases(sorted(keys))}
        if releases.keys() != keys:
            raise ValueError("missing registry release")
        if any(releases[item.plugin_version_id].plugin.id != item.plugin_id for item in rows):
            raise ValueError("wrong release owner")
        templates = {}
        protected = set()
        for key, release in releases.items():
            plugin = release.plugin.entity
            if not plugin:
                raise ValueError("missing release owner")
            if release.event_journals.ids or plugin.passport_id == JOURNAL_ID:
                protected.add(key)
            templates[key] = Selection.from_release(release, params.organization, key in protected)
        if params.wheel_digest is not None or params.wheel_references is not None:
            actual = params.wheel_references
            candidate = templates[params.version]
            if actual is None or params.wheel_digest != candidate.digest:
                raise ValueError("reviewed reference declarations differ from the selected wheel")
            expected = candidate.references
            if (actual.version, set(actual.targets), set(actual.uses)) != (
                expected.version, set(expected.targets), set(expected.uses)
            ):
                raise ValueError("reviewed reference declarations differ from the selected wheel")
        return {
            "snapshots": state["snapshots"],
            "templates": templates,
            "protected": protected,
            "started": state["started"],
        }

    @result_instance("snapshots", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("templates", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("protected", set, required=True)  # type: ignore[untyped-decorator]
    @result_instance("expected", set, required=True)  # type: ignore[untyped-decorator]
    @result_instance("started", list, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Identify protected selections independently of installer evidence")
    async def protected_aspect(
        self, params: ReviewChangeParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        _ = box, connections
        snapshots = cast(list[list[OrganizationPluginCoreEntity]], state["snapshots"])
        templates = cast(dict[str, Selection], state["templates"])
        protected = cast(set[str], state["protected"])
        candidate = templates[params.version]
        outgoing = {d.passport_id for d in candidate.needs}
        if params.mode == "switch":
            for row in snapshots[0]:
                if row.id == params.installation:
                    outgoing.update(d.passport_id for d in templates[row.plugin_version_id].needs)
        expected = set()
        for rows in snapshots:
            for row in rows:
                if row.plugin_version_id not in protected:
                    continue
                peer = templates[row.plugin_version_id]
                related = peer.passport_id in outgoing or any(
                    d.passport_id == candidate.passport_id for d in peer.needs
                )
                if row.id == params.installation or (related and row.state.current_state in ("enabled", "disabled")):
                    expected.add((row.id, row.plugin_version_id))
        return {
            "snapshots": snapshots,
            "templates": templates,
            "protected": protected,
            "started": state["started"],
            "expected": expected,
        }

    @result_instance("snapshots", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("templates", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("protected", set, required=True)  # type: ignore[untyped-decorator]
    @result_instance("approved", set, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Establish protected selections independently and require uninterrupted approval or absence")
    async def approvals_aspect(
        self, params: ReviewChangeParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        _ = box
        store = cast(PluginRegistryStorageWrapper, connections[REGISTRY])
        snapshots = cast(list[list[OrganizationPluginCoreEntity]], state["snapshots"])
        templates = cast(dict[str, Selection], state["templates"])
        protected = cast(set[str], state["protected"])
        expected = cast(set[tuple[str, str]], state["expected"])
        approved: set[tuple[str, str]] = set()
        if protected and params.mode == "install":
            if expected:
                start = cast(list[datetime], state["started"])[0]
                facts = {}
                for subset in ("all", "approved_at_review", "approved_now", "same_generation"):
                    rows = await store.approval_facts(params.organization, params.installation, start, subset)
                    facts[subset] = {(r.id, r.plugin_version_id) for r in rows}
                    if len(rows) != len(facts[subset]):
                        raise ValueError("ambiguous approval evidence")
                if (
                    facts["all"] != expected
                    or facts["same_generation"] != expected
                    or facts["approved_now"] != facts["approved_at_review"]
                ):
                    raise ValueError("changed or missing approval evidence")
                approved = facts["approved_now"]
        elif protected and params.mode == "switch":
            if params.generation:
                approved.add((params.installation, params.version))
            peer = params.peer_approval
            if (
                peer and peer.organization == params.organization and peer.installation != params.installation
                and (peer.installation, peer.version) in expected and templates[peer.version].digest == peer.digest
            ):
                approved.add((peer.installation, peer.version))
                templates = {**templates, peer.version: replace(templates[peer.version], generation=str(peer.generation))}
        elif protected:
            grant = await store.journal_access(params.organization)
            if grant:
                approved.add((str(grant.organization_plugin.id), str(grant.plugin_version.id)))
        return {"snapshots": snapshots, "templates": templates, "protected": protected, "approved": approved}

    @result_instance("authorized", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("candidate", Selection, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Bind periods and approvals to the selected installation and the exact proposed release")
    async def authority_aspect(
        self, params: ReviewChangeParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        _ = connections, box
        templates = cast(dict[str, Selection], state["templates"])
        protected = cast(set[str], state["protected"])
        approved = cast(set[tuple[str, str]], state["approved"])
        candidate = templates[params.version]
        allowed = (
            params.version not in protected
            or (params.installation, params.version) in approved
            or params.mode == "grant"
        )
        if params.mode in ("install", "switch") and not (allowed and candidate.compatible):
            raise ValueError("missing approval or incompatible release")
        proposed = replace(
            candidate,
            installation=params.installation,
            approved=allowed and params.mode != "revoke",
            generation=params.generation,
            state="disabled" if params.mode == "disable" else "enabled",
        )
        authorized = []
        for rows in cast(list[list[OrganizationPluginCoreEntity]], state["snapshots"]):
            authorized.append(
                tuple(
                    replace(
                        templates[r.plugin_version_id],
                        installation=r.id,
                        period=(r.updated_at or r.created_at) if r.is_field_loaded("created_at") else None,
                        state=r.state.current_state,
                        approved=r.plugin_version_id not in protected or (r.id, r.plugin_version_id) in approved,
                    )
                    for r in rows
                )
            )
        return {"authorized": authorized, "candidate": proposed}

    @result_instance("decisions", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("groups", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("authorized", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("candidate", Selection, required=True)  # type: ignore[untyped-decorator]
    @result_instance("identity", str, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Resolve the proposed and previous selections using the same decision")
    async def proposals_aspect(
        self, params: ReviewChangeParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        _ = connections
        candidate = cast(Selection, state["candidate"])
        decisions = []
        groups = []
        for selected in cast(list[tuple[Selection, ...]], state["authorized"]):
            previous = next((s for s in selected if s.installation == params.installation), None)
            if previous and previous.passport_id != candidate.passport_id:
                raise ValueError("changed plugin identity")
            proposal = replace(candidate, period=previous.period if previous else None)
            if params.mode == "switch":
                groups.append(selected)
                decisions.append(
                    await box.run(
                        ResolvePluginConnectionsAction,
                        ConnectionParams(organization=params.organization, selections=selected),
                    )
                )
            groups.append((*[s for s in selected if s.passport_id != proposal.passport_id], proposal))
            decisions.append(
                await box.run(
                    ResolvePluginConnectionsAction,
                    ConnectionParams(
                        organization=params.organization,
                        selections=selected,
                        candidate=proposal,
                        queue=params.mode == "queue",
                    ),
                )
            )
        return {"groups": groups, "decisions": decisions, "identity": candidate.passport_id,
                "candidate": candidate, "authorized": state["authorized"]}

    @result_instance("decisions", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("references", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("groups", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("authorized", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("candidate", Selection, required=True)  # type: ignore[untyped-decorator]
    @result_instance("identity", str, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Recheck required and optional uses at each reviewed installation period")
    async def references_aspect(
        self, params: ReviewChangeParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        _ = connections
        groups = cast(list[tuple[Selection, ...]], state["groups"])
        identity = cast(str, state["identity"])
        decisions = []
        references: list[tuple[ReferenceUseDecision, ...]] = []
        for group, decision in zip(groups, cast(list[ConnectionDecisionResult], state["decisions"]), strict=True):
            if not any(item.references.uses for item in group):
                decisions.append(decision)
                references.append(())
                continue
            resolved = await box.run(ResolveReferenceUsesAction, ResolveReferenceUsesParams(
                organization=params.organization, selections=group, connections=decision.connections, subject=identity,
            ))
            blocked = tuple(sorted(set(decision.blocked).union(resolved.blocked)))
            decisions.append(decision.model_copy(update={"blocked": blocked}))
            references.append(resolved.uses)
        return {"groups": groups, "decisions": decisions, "references": references, "identity": identity,
                "candidate": state["candidate"], "authorized": state["authorized"]}

    @result_instance("authorized", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("candidate", Selection, required=True)  # type: ignore[untyped-decorator]
    @result_instance("effects", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("decisions", list, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Select effects in both directions, including selection periods, paths and inherited keys")
    async def effects_aspect(
        self, params: ReviewChangeParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        _ = connections, box
        identity = cast(str, state["identity"])
        decisions = cast(list[ConnectionDecisionResult], state["decisions"])
        effects = []
        for items, decision, uses in zip(
            cast(list[tuple[Selection, ...]], state["groups"]), decisions,
            cast(list[tuple[ReferenceUseDecision, ...]], state["references"]), strict=True,
        ):
            edges = tuple(
                e for e in decision.connections if identity in (e.consumer, e.provider) and e.reason != "inactive"
            )
            involved = {identity} | {e.consumer for e in edges} | {e.provider for e in edges}
            # A disabled consumer can retain a protection even though its ordinary connection is inactive.
            for use in uses:
                involved.update((use.consumer, use.owner))
            members = tuple(
                sorted(
                    (s for s in items if s.passport_id in involved and s.state in ("enabled", "disabled")),
                    key=lambda s: s.passport_id,
                )
            )
            if params.mode in ("install", "switch") and any(s.period is None for s in members):
                raise ValueError("missing relevant selection period")
            owners = {s.name for s in members}
            effects.append(
                Effects(
                    members,
                    edges,
                    tuple((n.full_name, n.scope) for n in decision.visible if n.owner in owners),
                    tuple(sorted((k, v) for k, v in decision.unavailable.items() if k.partition(":")[0] in owners)),
                    uses,
                )
            )
        return {"decisions": decisions, "effects": effects, "candidate": state["candidate"], "authorized": state["authorized"]}

    @result_instance("selections", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("candidate", Selection, required=True)  # type: ignore[untyped-decorator]
    @result_instance("effects", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("decisions", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("events", list, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Reject stale event authorization between the queued attempt and its activation")
    async def events_aspect(self, params: ReviewChangeParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        candidate = cast(Selection, state["candidate"])
        snapshots = cast(list[tuple[Selection, ...]], state["authorized"])
        events: list[PlanEventChangeResult] = []
        for index, selections in enumerate(snapshots):
            at = None
            if params.mode == "install" and index == 0:
                at = next(s.period for s in selections if s.installation == params.installation)
            plan = await box.run(PlanEventChangeAction, PlanEventChangeParams(
                organization=UUID(params.organization), selections=selections, candidate=candidate, at=at,
            ), connections)
            events.append(plan)
        if params.mode == "install" and events[0] != events[-1]:
            raise ValueError("stale installation event coverage")
        return {"decisions": state["decisions"], "effects": state["effects"], "selections": snapshots[-1],
                "candidate": candidate, "events": events}

    @summary_aspect("Refuse stale activation and preserve the prior working selection")
    async def review_summary(
        self, params: ReviewChangeParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> ReviewChangeResult:
        _ = connections, box
        decisions = cast(list[ConnectionDecisionResult], state["decisions"])
        effects = cast(list[Effects], state["effects"])
        if params.mode == "install" and effects[0] != effects[-1]:
            raise ValueError("stale installation review")
        if params.mode in ("install", "switch") and (decisions[-1].blocked or decisions[-1].cycle):
            raise ValueError("dependency cycle or missing active dependency")
        return ReviewChangeResult(
            proposed=decisions[-1], effects=tuple(effects), reference_uses=effects[-1].reference_uses,
            selections=cast(tuple[Selection, ...], state["selections"]), candidate=cast(Selection, state["candidate"]),
            event_effects=cast(list[PlanEventChangeResult], state["events"])[-1].event_effects,
        )
