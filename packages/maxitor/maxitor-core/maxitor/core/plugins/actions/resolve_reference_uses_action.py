"""Derive protected uses from direct connections in a single organization."""

from __future__ import annotations

from typing import Any, cast

from maxitor.core.plugins.actions.resolve_plugin_connections_action import Connection, Selection
from maxitor.core.plugins.installer_role import InstallerRole
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.reference_use_decision import ReferenceUseDecision
from maxitor.core.roles import AccountRole
from maxitor_plugin_sdk.references import target_compatible
from pydantic import Field

from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class ResolveReferenceUsesParams(BaseParams):
    organization: str = Field(description="Organization whose releases were resolved")
    selections: tuple[Selection, ...] = Field(description="Exact selections after any proposed substitution")
    connections: tuple[Connection, ...] = Field(description="Direct connections for those selections")
    subject: str = Field(default="", description="When reviewing a change, limit effects to both sides of this passport")


class ResolveReferenceUsesResult(BaseResult):
    uses: tuple[ReferenceUseDecision, ...] = Field(description="Declared uses with individual reasons")
    blocked: tuple[str, ...] = Field(description="Required peers preventing this change, or affected consumers")


@meta(description="Check declared protected uses on direct plugin connections", domain=PluginsDomain)
@check_roles(AccountRole, InstallerRole)
class ResolveReferenceUsesAction(BaseAction[ResolveReferenceUsesParams, ResolveReferenceUsesResult]):
    """Only a selected, approved connection can carry the exact type declared by its owner."""

    @result_instance("selected", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("edges", dict, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Index the scoped selections and reject ambiguous direct evidence")
    async def scope_aspect(
        self, params: ResolveReferenceUsesParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        _ = state, box, connections
        selected = {}
        for item in params.selections:
            if item.organization != params.organization or item.state == "removed":
                continue
            if item.passport_id in selected:
                raise ValueError("ambiguous reference participant")
            selected[item.passport_id] = item
        edges = {(edge.consumer, edge.provider): edge for edge in params.connections}
        if len(edges) != len(params.connections):
            raise ValueError("ambiguous reference connection")
        return {"selected": selected, "edges": edges}

    @result_instance("uses", tuple, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Bind each use to its direct dependency and compare the selected owner contract")
    async def contracts_aspect(
        self, params: ResolveReferenceUsesParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        _ = box, connections
        selected = cast(dict[str, Selection], state["selected"])
        edges = cast(dict[tuple[str, str], Connection], state["edges"])
        uses = []
        for identity, consumer in sorted(selected.items()):
            if not consumer.references.uses:
                continue
            declared = {need.passport_id: need for need in consumer.needs}
            for use in consumer.references.uses:
                if params.subject and params.subject not in (identity, use.owner):
                    continue
                need = declared.get(use.owner)
                edge = edges.get((identity, use.owner))
                owner = selected.get(use.owner)
                if need is None or use.owner == identity or len(declared) != len(consumer.needs):
                    raise ValueError(f"undeclared reference dependency {identity} -> {use.owner}")
                optional = need.provider_name is not None
                if not edge or edge.optional != optional:
                    raise ValueError(f"missing direct reference decision {identity} -> {use.owner}")
                reason = edge.reason
                if reason == "connected":
                    if owner is None or owner.state != "enabled" or consumer.state != "enabled":
                        reason = "inactive" if consumer.state != "enabled" else "missing"
                    elif not consumer.approved or not owner.approved:
                        reason = "approval"
                    elif not target_compatible(consumer.references, use, owner.references):
                        reason = "incompatible"
                uses.append(ReferenceUseDecision(
                    consumer=identity, owner=use.owner, target=use.target, source=use.source,
                    relation=use.relation, optional=optional, reason=reason,
                ))
        return {"uses": tuple(uses)}

    @summary_aspect("Refuse an incompatible required use and leave each unavailable optional use inactive")
    async def resolution_summary(
        self, params: ResolveReferenceUsesParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> ResolveReferenceUsesResult:
        _ = box, connections
        uses = cast(tuple[ReferenceUseDecision, ...], state["uses"])
        blockers = {
            item.owner if params.subject == item.consumer else item.consumer
            for item in uses if not item.optional and item.reason not in ("connected", "inactive")
        }
        return ResolveReferenceUsesResult(uses=uses, blocked=tuple(sorted(blockers)))
