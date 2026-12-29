"""Check release continuity and the refusal-only preflight for a destructive change."""

from collections.abc import Callable
from typing import Any, Literal, cast
from uuid import UUID

from maxitor.core.plugins.actions.resolve_plugin_connections_action import Dependency, Selection
from maxitor.core.plugins.installer_role import InstallerRole
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.roles import AccountRole
from maxitor_plugin_sdk.compat import within
from maxitor_plugin_sdk.references import ReferenceUse, target_compatible
from maxitor_plugin_sdk.references.reference_inventory import ReferenceInventory
from maxitor_plugin_sdk.references.reference_link_evidence import ReferenceLinkEvidence
from pydantic import Field

from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class CheckReferenceChangeParams(BaseParams):
    organization: UUID = Field(description="Organization under the deployment and lifecycle guards")
    selections: tuple[Selection, ...] = Field(description="Current reviewed releases including disabled peers")
    candidate: Selection | None = Field(description="Affected installation, absent for organization removal")
    operation: Literal["enable", "disable", "switch", "remove", "remove_organization"] = Field(description="Lifecycle proposal")
    operation_id: UUID | None = Field(default=None, description="Private maintenance operation holding destructive preflight")
    inventories: tuple[ReferenceInventory, ...] = Field(default=(), description="Backend evidence collected outside the registry")
    epochs: tuple[tuple[UUID, int], ...] = Field(default=(), description="Installation epochs from the acquired holds")


class CheckReferenceChangeResult(BaseResult):
    allowed: bool = Field(description="Reference continuity is proven for this proposal")
    reason: str = Field(description="Safe refusal reason, empty on success")
    participants: tuple[str, ...] = Field(description="Affected installation identities including inactive releases")


@meta(description="Preserve reference obligations across administrative changes", domain=PluginsDomain)
@check_roles(AccountRole, InstallerRole)
class CheckReferenceChangeAction(BaseAction[CheckReferenceChangeParams, CheckReferenceChangeResult]):
    @cast(Callable[[Any], Any], result_instance("members", dict))
    @regular_aspect("Identify the unique live installation of every selected release in this organization")
    async def members_aspect(self, params: CheckReferenceChangeParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        rows = tuple(s for s in params.selections if s.state in ("enabled", "disabled"))
        members = {s.passport_id: s for s in rows}
        if (params.candidate is None) != (params.operation == "remove_organization") or len(members) != len(rows) or any(
            row.organization != str(params.organization) for row in rows
        ):
            raise ValueError("ambiguous reference selection")
        return {"members": members}

    @result_instance("members", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("reason", str, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Verify the installation, release authority and declarations independently of enabled state")
    async def declarations_aspect(self, params: CheckReferenceChangeParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        members = cast(dict[str, Selection], state["members"])
        candidate = params.candidate
        reason = ""
        if candidate:
            current = members.get(candidate.passport_id)
            if not current or candidate.organization != current.organization or candidate.installation != current.installation:
                raise ValueError("stale reference installation")
            before, after = current.references, candidate.references
            if params.operation != "switch" and (
                current.version_id != candidate.version_id or current.digest != candidate.digest or before != after
            ):
                reason = "stale_review"
            elif params.operation in ("enable", "switch") and (not candidate.approved or not candidate.compatible):
                reason = "reference_unavailable"
            elif before.version and (
                after.version != before.version or not set(before.targets).issubset(after.targets)
                or not set(before.uses).issubset(after.uses)
            ):
                reason = "reference_contract_lost"
        return {"members": members, "reason": reason}

    @cast(Callable[[Any], Any], result_instance("selected", dict, required=True))
    @cast(Callable[[Any], Any], result_instance("participants", set, required=True))
    @cast(Callable[[Any], Any], result_instance("reason", str, required=True))
    @cast(Callable[[Any], Any], result_instance("links", list, required=True))
    @regular_aspect("Collect all direct uses touching the proposed installation in declaration order")
    async def peers_aspect(self, params: CheckReferenceChangeParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        members = cast(dict[str, Selection], state["members"])
        candidate = params.candidate
        selected = members.copy()
        if candidate:
            selected[candidate.passport_id] = candidate
        identity = candidate.passport_id if candidate else None
        participants = {identity} if identity else set(selected)
        links = []
        for consumer in selected.values():
            needs = {need.passport_id: need for need in consumer.needs}
            for use in consumer.references.uses:
                if identity and identity not in (consumer.passport_id, use.owner):
                    continue
                participants.update((consumer.passport_id, use.owner))
                links.append((consumer, selected.get(use.owner), needs.get(use.owner), use))
        return {"selected": selected, "participants": participants, "reason": state["reason"], "links": links}

    @result_instance("affected", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("reason", str, required=True)  # type: ignore[untyped-decorator]
    @cast(Callable[[Any], Any], result_instance("links", list, required=True))
    @regular_aspect("Expand removal to connected peers and identify each affected installation once")
    async def affected_aspect(self, params: CheckReferenceChangeParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        selected = cast(dict[str, Selection], state["selected"])
        participants = set(cast(set[str], state["participants"]))
        if params.operation == "remove":
            # A shared peer can also have links to surviving installations. Verify both ends
            # of those links before deciding which obligations belong to the departing party.
            connected: dict[str, set[str]] = {key: set() for key in selected}
            for key, row in selected.items():
                for use in row.references.uses:
                    if use.owner in selected:
                        connected[key].add(use.owner)
                        connected[use.owner].add(key)
            frontier = list(participants)
            while frontier:
                for other in connected.get(frontier.pop(), set()) - participants:
                    participants.add(other)
                    frontier.append(other)
        affected = {s.installation: s for key, s in selected.items() if key in participants and s.references.version}
        if len(affected) != sum(1 for s in selected.values() if s.passport_id in participants and s.references.version):
            raise ValueError("ambiguous reference installation")
        return {"affected": affected, "reason": state["reason"], "links": state["links"]}

    @cast(Callable[[Any], Any], result_instance("affected", dict))
    @cast(Callable[[Any], Any], result_instance("reason", str))
    @regular_aspect("Keep optional outages reversible and reject a release that strands either end of a reviewed use")
    async def compatibility_aspect(self, params: CheckReferenceChangeParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        reason = cast(str, state["reason"])
        links = cast(list[tuple[Selection, Selection | None, Dependency | None, ReferenceUse]], state["links"])
        for consumer, owner, need, use in links:
            if not need:
                reason = "reference_contract_lost"
                continue
            compatible = bool(
                owner and owner.compatible and consumer.compatible
                and (not need.provider_name or need.provider_name == owner.name)
                and within(owner.version, need.version_range)
                and target_compatible(consumer.references, use, owner.references)
            )
            if params.operation == "switch" and owner and not compatible:
                reason = "reference_incompatible"
            required = consumer.state == "enabled" and not need.provider_name
            available = compatible and owner and owner.state == "enabled" and owner.approved and consumer.approved
            if params.operation in ("disable", "enable", "switch") and required and not available:
                reason = "dependency_disabled"
        return {"affected": state["affected"], "reason": reason}

    @result_instance("affected", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("reason", str, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Verify a complete observation of every selected participant before inspecting obligations")
    async def evidence_aspect(self, params: CheckReferenceChangeParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        affected = cast(dict[str, Selection], state["affected"])
        reason = cast(str, state["reason"])
        if params.operation in ("remove", "remove_organization"):
            epochs = dict(params.epochs)
            received: set[str] = set()
            for inventory in params.inventories:
                party = inventory.participant
                key = str(party.installation_id)
                row = affected.get(key)
                invalid_epoch = inventory.epoch < 1 or inventory.epoch != epochs.get(party.installation_id)
                wrong_source = party.organization_id != params.organization or inventory.operation_id != params.operation_id
                invalid_observation = key in received or wrong_source or invalid_epoch
                if (invalid_observation or not row
                        or (str(party.release_id), party.digest, party.period) != (row.version_id, row.digest, row.period)
                        or ("owner" in party.roles, "consumer" in party.roles) != (
                            bool(row.references.targets), bool(row.references.uses))):
                    reason = "reference_unverified"
                    break
                received.add(key)
            if received != affected.keys() or len(params.epochs) != len(affected):
                reason = "reference_unverified"
        return {"affected": affected, "reason": reason}

    @cast(Callable[[Any], Any], result_instance("participants", tuple, required=True))
    @cast(Callable[[Any], Any], result_instance("reason", str, required=True))
    @cast(Callable[[Any], Any], result_instance("records", tuple, required=True))
    @cast(Callable[[Any], Any], result_instance("releasing", set, required=True))
    @regular_aspect("Verify each participant's links and attribute local operations to observed generations")
    async def records_aspect(self, params: CheckReferenceChangeParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        affected = cast(dict[str, Selection], state["affected"])
        reason = cast(str, state["reason"])
        participants = tuple(sorted(affected))
        if reason or params.operation not in ("remove", "remove_organization"):
            return {"reason": reason, "participants": participants, "records": (), "releasing": set()}
        invalid = {"reason": "reference_unverified", "participants": participants, "records": (), "releasing": set()}
        releasing: set[UUID] = set()
        protected: dict[UUID, ReferenceLinkEvidence] = {}
        attached: dict[UUID, ReferenceLinkEvidence] = {}
        pending: dict[UUID, ReferenceLinkEvidence] = {}
        for inventory in params.inventories:
            party = inventory.participant.installation_id
            # One side cannot use its peer's observation to justify a local operation.
            local = set()
            for records, destination in (
                (inventory.protections, protected), (inventory.attachments, attached), (inventory.pending_links, pending),
            ):
                for link in records:
                    owner = affected.get(str(link.owner))
                    consumer = affected.get(str(link.consumer))
                    wrong_side = party != (link.owner if destination is protected else link.consumer)
                    duplicate = wrong_side or link.generation in destination
                    if not owner or not consumer or duplicate or link.target.type not in owner.references.targets:
                        return invalid
                    declared = (owner.passport_id, link.target.type, link.source.type, link.relation)
                    if not any((use.owner, use.target, use.source, use.relation) == declared for use in consumer.references.uses):
                        return invalid
                    destination[link.generation] = link
                    local.add(link.generation)
            generations = dict(inventory.pending_generations)
            referenced = set(inventory.live).union(inventory.releases, generations.values())
            if (referenced - local or len(generations) != len(inventory.pending_generations)
                    or generations.keys() - set(inventory.pending)):
                return invalid
            if set(inventory.pending) - generations.keys():
                # Legacy evidence cannot prove which endpoint an unfinished operation touches.
                reason = "reference_in_use"
            releasing.update(inventory.releases)
        return {"reason": reason, "participants": participants, "records": (protected, attached, pending), "releasing": releasing}

    @result_instance("participants", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("reason", str, required=True)  # type: ignore[untyped-decorator]
    @result_instance("obligations", list, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Pair owner protections with consumer attachments and pending attempts by generation")
    async def obligations_aspect(self, params: CheckReferenceChangeParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        participants = state["participants"]
        reason = cast(str, state["reason"])
        records = cast(tuple[dict[UUID, ReferenceLinkEvidence], ...], state["records"])
        if not records:
            return {"reason": reason, "participants": participants, "obligations": []}
        # Even a legacy refusal still needs pairing. A mismatched generation invalidates
        # the evidence, and a release in progress has its own, more specific refusal.
        protected, attached, pending = records
        releasing = cast(set[UUID], state["releasing"])
        obligations: list[tuple[ReferenceLinkEvidence, bool, bool]] = []
        for generation in protected.keys() | attached.keys() | pending.keys():
            saved, protection, attempt = attached.get(generation), protected.get(generation), pending.get(generation)
            record = saved or protection or attempt
            invalid_attachment = saved and (attempt or saved != protection)
            if not record or invalid_attachment or (attempt and protection and attempt != protection):
                return {"reason": "reference_unverified", "participants": participants, "obligations": []}
            obligations.append((record, generation in releasing, bool(saved or attempt)))
        return {"reason": reason, "participants": participants, "obligations": obligations}

    @summary_aspect("Separate departing obligations from verified links between survivors")
    async def preflight_summary(self, params: CheckReferenceChangeParams, state: BaseState, box: ToolsBox, connections: Connections) -> CheckReferenceChangeResult:
        participants = cast(tuple[str, ...], state["participants"])
        reason = cast(str, state["reason"])
        endpoint = UUID(params.candidate.installation) if params.candidate and params.operation == "remove" else None
        for record, releasing, paired in cast(list[tuple[ReferenceLinkEvidence, bool, bool]], state["obligations"]):
            if endpoint is None or endpoint in (record.owner, record.consumer):
                if releasing:
                    reason = "reference_release_pending"
                elif reason != "reference_release_pending":
                    reason = "reference_in_use"
            elif not paired:
                return CheckReferenceChangeResult(allowed=False, reason="reference_unverified", participants=participants)
        return CheckReferenceChangeResult(allowed=not reason, reason=reason, participants=participants)
