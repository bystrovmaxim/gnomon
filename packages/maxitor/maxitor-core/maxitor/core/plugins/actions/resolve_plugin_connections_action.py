"""Resolve direct connections from one organization's selected releases without reading runtime processes."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Any, cast

from maxitor.core.datamodel.plugins.plugin_version_core_entity import PluginVersionCoreEntity
from maxitor.core.extensions.core_extension_role import CoreExtensionRole
from maxitor.core.plugins.actions.administrator import fits_core
from maxitor.core.plugins.event_authority_role import EventAuthorityRole
from maxitor.core.plugins.installer_role import InstallerRole
from maxitor.core.plugins.organization_tree import dependency_order
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.tree_builder import Node, PluginFile, TreeRefusedError, build_tree, core_nodes
from maxitor.core.roles import AccountRole, EventWriterRole
from maxitor_plugin_sdk.checks import PLACEHOLDER, find_cycle
from maxitor_plugin_sdk.compat import within
from maxitor_plugin_sdk.references import ReferenceDeclarations, ReferenceUse
from pydantic import Field

from aoa.action_machine.auth import GuestRole
from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


@dataclass(frozen=True)
class Dependency:
    """Only optional declarations bind the provider's short name before installation."""

    passport_id: str
    version_range: str
    provider_name: str | None = None


@dataclass(frozen=True)
class Selection:
    """An immutable input to the decision, including a proposed release when applicable."""

    organization: str
    passport_id: str
    name: str
    version_id: str
    version: str
    state: str
    installation: str = ""
    digest: str = ""
    period: datetime | None = None
    approved: bool = True
    compatible: bool = True
    needs: tuple[Dependency, ...] = ()
    nodes: tuple[Node, ...] = ()
    generation: str | None = None
    title: str = ""
    event_writers: tuple[str, ...] = ()
    references: ReferenceDeclarations = field(default_factory=ReferenceDeclarations)

    @classmethod
    def from_release(cls, release: PluginVersionCoreEntity, organization: str, protected: bool) -> Selection:
        """Map the same declared relations for admission and live reads."""
        plugin = release.plugin.entity
        if not plugin:
            raise ValueError("missing release owner")
        required = tuple(Dependency(d.passport_id, d.version_range) for d in release.dependencies.entities)
        optional = tuple(
            Dependency(d.passport_id, d.version_range, d.provider_name) for d in release.optional_dependencies.entities
        )
        nodes = tuple(
            Node(
                n.full_name,
                plugin.name,
                n.parent,
                n.position,
                n.node_order,
                n.title,
                n.icon,
                n.page,
                n.each_source,
                n.each_key,
                ("administrator",) if protected else tuple(n.roles),
                n.opens,
            )
            for n in release.nodes.entities
        )
        targets = release.reference_targets.entities
        uses = release.reference_uses.entities
        contracts = {target.contract_version for target in targets} | {use.contract_version for use in uses}
        if contracts and contracts != {1}:
            raise ValueError("unsupported reference contract on the selected release")
        return cls(
            organization=organization,
            references=ReferenceDeclarations(
                version=1 if contracts else None,
                targets=tuple(target.target_type for target in targets),
                uses=tuple(ReferenceUse(
                    owner=use.owner_passport_id, target=use.target_type, source=use.source_type, relation=use.relation,
                ) for use in uses),
            ),
            passport_id=plugin.passport_id,
            name=plugin.name,
            title=plugin.title,
            version_id=release.id,
            version=release.version,
            state="enabled",
            digest=release.sha256,
            needs=required + optional,
            event_writers=tuple(s.writer_key for s in release.event_subscriptions.entities),
            nodes=nodes,
            compatible=release.state.current_state == "active" and fits_core(release.core_range),
        )


@dataclass(frozen=True)
class Connection:
    """Reason for a direct edge, independently of its navigation."""

    consumer: str
    provider: str
    optional: bool
    reason: str


class ConnectionParams(BaseParams):
    organization: str = Field(description="Organization whose selected releases are in scope")
    selections: tuple[Selection, ...] = Field(description="Current or historical snapshot")
    candidate: Selection | None = Field(default=None, description="Exact replacement for one identity")
    queue: bool = Field(default=False, description="Permit a disabled installed prerequisite while queueing")


class ConnectionDecisionResult(BaseResult):
    connections: tuple[Connection, ...] = Field(description="Direct edges with internal reasons")
    blocked: tuple[str, ...] = Field(description="Required prerequisites preventing the proposal")
    cycle: tuple[str, ...] = Field(description="Stable closed chain of activated edges")
    visible: tuple[Node, ...] = Field(description="Eligible nodes before role and object checks")
    owners: tuple[str, ...] = Field(description="Eligible owners in assembly order")
    unavailable: dict[str, str] = Field(description="Hidden branches and their causes")


@meta(description="Evaluate direct plugin connections and attachment scopes", domain=PluginsDomain)
@check_roles(AccountRole, InstallerRole, GuestRole, CoreExtensionRole, EventAuthorityRole, EventWriterRole)
class ResolvePluginConnectionsAction(BaseAction[ConnectionParams, ConnectionDecisionResult]):
    """Evaluate the proposed graph as a whole. A missing attachment cannot break a dependency cycle."""

    @result_instance("selected", dict, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Substitute a candidate by full passport identity within the selected organization")
    async def bind_aspect(self, params: ConnectionParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        _ = state, box, connections
        selected: dict[str, Selection] = {}
        for item in params.selections:
            if item.organization != params.organization or item.state == "removed":
                continue
            if item.passport_id in selected:
                raise ValueError("ambiguous installation")
            selected[item.passport_id] = item
        if params.candidate and params.candidate.organization == params.organization:
            selected[params.candidate.passport_id] = params.candidate
        return {"selected": selected}

    @result_instance("selected", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("edges", list, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Bind each prerequisite and optional provider to its actual identity, contract and consent")
    async def eligibility_aspect(self, params: ConnectionParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        _ = params, box, connections
        selected = cast(dict[str, Selection], state["selected"])
        names = {x.name for x in selected.values() if x.state in ("enabled", "disabled")}
        edges = []
        for key, consumer in sorted(selected.items()):
            for need in sorted(consumer.needs, key=lambda d: d.passport_id):
                other = selected.get(need.passport_id)
                reason = "connected"
                if consumer.state != "enabled":
                    reason = "inactive"
                elif not consumer.approved:
                    reason = "approval"
                elif not other:
                    reason = "identity" if need.provider_name in names else "missing"
                elif other.state not in ("enabled", "disabled"):
                    reason = "missing"
                elif need.provider_name and need.provider_name != other.name:
                    reason = "identity"
                elif not within(other.version, need.version_range):
                    reason = "version"
                elif not consumer.compatible or not other.compatible:
                    reason = "incompatible"
                elif other.state == "disabled":
                    reason = "disabled"
                elif not other.approved:
                    reason = "approval"
                edges.append(Connection(key, need.passport_id, need.provider_name is not None, reason))
        return {"selected": state["selected"], "edges": edges}

    @result_instance("selected", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("edges", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("graph", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("blocked", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("cycle", tuple, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Check incoming and outgoing required edges and close the first active cycle in stable order")
    async def graph_aspect(self, params: ConnectionParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        _ = box, connections
        graph: dict[str, set[str]] = {}
        blocked = set()
        target = params.candidate.passport_id if params.candidate else None
        removing = params.candidate is not None and params.candidate.state == "removing"
        selected = cast(dict[str, Selection], state["selected"])
        for edge in cast(list[Connection], state["edges"]):
            if removing and edge.provider == target and not edge.optional and edge.consumer != target:
                if selected[edge.consumer].state not in ("failed", "removed"):
                    blocked.add(edge.consumer)
                continue
            if edge.reason == "connected":
                graph.setdefault(edge.consumer, set()).add(edge.provider)
            elif edge.optional or edge.reason == "inactive" or (params.queue and edge.reason == "disabled"):
                continue
            elif target in (edge.consumer, edge.provider):
                blocked.add(edge.provider if edge.consumer == target else edge.consumer)
        return {
            "selected": state["selected"],
            "edges": state["edges"],
            "graph": graph,
            "blocked": tuple(sorted(blocked)),
            "cycle": tuple(find_cycle(graph) or ()),
        }

    @result_instance("edges", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("cycle", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("blocked", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("selected", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("graph", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("navigation", dict, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Keep only dependencies that contribute to navigation order")
    async def navigation_aspect(
        self, params: ConnectionParams, state: BaseState, box: ToolsBox, connections: Connections,
    ) -> dict[str, Any]:
        graph = cast(dict[str, set[str]], state["graph"])
        selected = cast(dict[str, Selection], state["selected"])
        # An optional API with no attached nodes must not reorder the organization's roots.
        navigation = {}
        for key, targets in graph.items():
            consumer = selected[key]
            parents = {node.parent.partition(":")[0] for node in consumer.nodes}
            navigation[key] = {
                d.passport_id for d in consumer.needs
                if d.passport_id in targets and (not d.provider_name or d.provider_name in parents)
            }
        return {
            "selected": selected, "graph": graph, "navigation": navigation,
            "edges": state["edges"], "blocked": state["blocked"], "cycle": state["cycle"],
        }

    @result_instance("edges", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("cycle", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("blocked", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("ordered", list, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Order visible owners and bind optional attachment namespaces to their exact eligible provider")
    async def order_aspect(self, params: ConnectionParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        _ = box, connections, params
        graph = cast(dict[str, set[str]], state["graph"])
        selected = cast(dict[str, Selection], state["selected"])
        ordered = []
        removing = params.candidate is not None and params.candidate.state == "removing"
        if not state["cycle"] and (not state["blocked"] or removing):
            enabled = [
                {"passport_id": k, "name": s.name}
                for k, s in selected.items()
                if s.state == "enabled" and s.approved and s.compatible
            ]
            navigation = cast(dict[str, set[str]], state["navigation"])
            for row in dependency_order(enabled, navigation):
                consumer = selected[row["passport_id"]]
                direct = graph.get(consumer.passport_id, set())
                providers = frozenset(selected[k].name for k in direct)
                optional = {d.provider_name: d.passport_id in direct for d in consumer.needs if d.provider_name}
                # Even a blocked review must describe independent pages and the branches that would disappear.
                if removing and params.candidate:
                    optional[params.candidate.name] = False
                ordered.append((PluginFile(consumer.name, providers, consumer.nodes), optional))
        return {"edges": state["edges"], "blocked": state["blocked"], "cycle": state["cycle"], "ordered": ordered}

    @result_instance("edges", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("cycle", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("blocked", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("files", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("unavailable", dict, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Prune individual optional targets and descendants with an unavailable inherited key")
    async def attachments_aspect(self, params: ConnectionParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        _ = params, box, connections
        unavailable: dict[str, str] = {}
        built = {node.full_name: node for node in build_tree(list(core_nodes()), [])}
        files = []
        for file, optional in cast(list[tuple[PluginFile, dict[str, bool]]], state["ordered"]):
            attached = set()
            shown = []
            for node in file.nodes:
                prefix = node.parent.partition(":")[0]
                parent = built.get(node.parent)
                if node.parent in attached or prefix in optional:
                    attached.add(node.full_name)
                if node.parent in unavailable:
                    unavailable[node.full_name] = "ancestor"
                    continue
                if prefix in optional and (not optional[prefix] or not parent):
                    unavailable[node.full_name] = "provider" if not optional[prefix] else "target"
                    continue
                if prefix == file.owner and not parent:
                    raise TreeRefusedError(f"navigation: invalid parent {node.parent!r}")
                scope = () if not parent else parent.scope + ((parent.each_key,) if parent.each_key else ())
                missing = set(PLACEHOLDER.findall(node.page or "")) - {*scope, node.each_key}
                if node.full_name in attached and (missing or node.each_key in scope):
                    unavailable[node.full_name] = "scope"
                    continue
                built[node.full_name] = replace(node, scope=scope)
                shown.append(node)
            files.append(replace(file, nodes=shown))
        return {
            "edges": state["edges"],
            "cycle": state["cycle"],
            "blocked": state["blocked"],
            "files": files,
            "unavailable": unavailable,
        }

    @summary_aspect("Check retained navigation against the shared tree rules and return the derived decision")
    async def decision_summary(self, params: ConnectionParams, state: BaseState, box: ToolsBox, connections: Connections) -> ConnectionDecisionResult:
        _ = params, box, connections
        files = cast(list[PluginFile], state["files"])
        return ConnectionDecisionResult(
            connections=tuple(cast(list[Connection], state["edges"])),
            blocked=cast(tuple[str, ...], state["blocked"]),
            cycle=cast(tuple[str, ...], state["cycle"]),
            owners=tuple(file.owner for file in files),
            visible=tuple(build_tree(list(core_nodes()), files)),
            unavailable=cast(dict[str, str], state["unavailable"]),
        )
