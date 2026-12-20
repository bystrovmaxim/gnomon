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

    @result_instance("affected", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("reason", str, required=True)  # type: ignore[untyped-decorator]
    @cast(Callable[[Any], Any], result_instance("links", list))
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
        affected = {s.installation: s for key, s in selected.items() if key in participants and s.references.version}
        return {"affected": affected, "reason": state["reason"], "links": links}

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

    @summary_aspect("Refuse destructive preflight on stale, missing, live or unfinished evidence")
    async def preflight_summary(
        self, params: CheckReferenceChangeParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> CheckReferenceChangeResult:
        affected = cast(dict[str, Selection], state["affected"])
        reason = cast(str, state["reason"])
        if params.operation in ("remove", "remove_organization") and affected:
            epochs = dict(params.epochs)
            received = set()
            for inventory in params.inventories:
                party = inventory.participant
                key = str(party.installation_id)
                row = affected.get(key)
                verified = row and (str(party.release_id), party.digest, party.period) == (row.version_id, row.digest, row.period)
                roles = row and ("owner" in party.roles, "consumer" in party.roles) == (
                    bool(row.references.targets), bool(row.references.uses),
                )
                held = inventory.operation_id == params.operation_id and inventory.epoch == epochs.get(party.installation_id)
                if key in received or not verified or not roles or not held or party.organization_id != params.organization:
                    reason = "reference_unverified"
                    break
                received.add(key)
                if inventory.live or inventory.protections or inventory.attachments or inventory.pending or inventory.releases:
                    reason = "reference_in_use"
            if received != affected.keys() or len(params.epochs) != len(affected):
                reason = "reference_unverified"
        return CheckReferenceChangeResult(allowed=not reason, reason=reason, participants=tuple(sorted(affected)))
