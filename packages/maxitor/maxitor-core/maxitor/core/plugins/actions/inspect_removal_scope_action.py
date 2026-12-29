"""Inspect a guarded registry snapshot without starting cleanup or writing review state."""

from datetime import datetime
from itertools import pairwise
from typing import Any, Literal, cast
from uuid import UUID

from maxitor.core.datamodel.plugins.removal_table_core_entity import RemovalTableCoreEntity
from maxitor.core.plugins.actions.plan_removal_batches_action import PlanRemovalBatchesAction, PlanRemovalBatchesParams
from maxitor.core.plugins.core_keys import core_keys
from maxitor.core.plugins.entities import OrganizationPluginCoreEntity, PluginVersionCoreEntity
from maxitor.core.plugins.installer_role import InstallerRole
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.removal_reference_binding import RemovalReferenceBinding
from maxitor.core.plugins.removal_scope_report import RemovalScopeReport
from maxitor.core.plugins.removal_scope_request import RemovalScopeRequest
from maxitor.core.plugins.schema_name import schema_name_of
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY
from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import PluginRegistryStorageWrapper
from maxitor.core.plugins.storage.wheel_storage import WHEELS_CONNECTION_KEY, WheelStorage
from maxitor.core.plugins.verified_removal_release import VerifiedRemovalRelease
from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID
from maxitor_plugin_sdk.references.reference_participant import ReferenceParticipant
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


class InspectRemovalScopeParams(RemovalScopeRequest, BaseParams):
    separate_releases: frozenset[UUID] = Field(
        default=frozenset(), exclude=True, repr=False, description="Reference stores bound by the installer only",
    )


class InspectRemovalScopeResult(RemovalScopeReport, BaseResult):
    tables: tuple[RemovalTableCoreEntity, ...] = Field(default=(), exclude=True, repr=False, description="Local physical order")
    resumed: bool = Field(default=False, exclude=True, description="A takeover was recorded after the initial pickup")
    passport_id: str = Field(default="", exclude=True, description="Installer-verified plugin identity")
    picked_up: bool = Field(default=False, exclude=True, description="A first pickup was recorded")
    bindings: tuple[RemovalReferenceBinding, ...] = Field(
        default=(), exclude=True, repr=False, description="Installer-local connection choices",
    )


@meta(description="Verify ownership of every managed copy before accepting removal", domain=PluginsDomain)
@check_roles(InstallerRole)
@connection(PluginRegistryStorageWrapper, key=REGISTRY, description="Read-only installer snapshot")
@connection(WheelStorage, key=WHEELS_CONNECTION_KEY, description="Immutable reviewed packages")
@depends(PlanRemovalBatchesAction, mode=UseCase.extend, description="Validate all physical layouts before acceptance")
class InspectRemovalScopeAction(BaseAction[InspectRemovalScopeParams, InspectRemovalScopeResult]):
    """Inspect one installation in the caller's registry snapshot.

    History determines which releases served the organization. Every deployment must also match its
    wheel, including unused releases that could contain an interrupted handover. Only the installer
    receives physical table order and reference bindings. A review on the core receives the digests.
    """

    @result_instance("history", tuple, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Reconcile the selected deployment with the original request and the open installation interval")
    async def history_aspect(self, params: InspectRemovalScopeParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        store = cast(PluginRegistryStorageWrapper, connections[REGISTRY])
        current = await store.removal_installation(params.organization, params.installation)
        allowed = ("removing",) if params.accepted else ("enabled", "disabled")
        requested = (str(params.installation), str(params.organization), str(params.release))
        if (current is None or current.state.current_state not in allowed
                or (current.id, current.organization_id, current.plugin_version_id) != requested):
            return {"history": ()}
        history = await store.installation_intervals(params.organization, params.installation)
        if (not history or history[0].operation not in ("RequestInstallAction", "GrantJournalAction")
                or (history[0].state.current_state, history[0].valid_from_at) != ("installing", current.created_at)):
            return {"history": ()}
        last = history[-1]
        if (last.valid_to_at, last.plugin_version_id, last.state.current_state, last.updated_at) != (
            None, current.plugin_version_id, current.state.current_state, current.updated_at,
        ):
            return {"history": ()}
        # A reinstall has its own creation time even when it selects the same plugin and release.
        identity = (current.id, current.organization_id, current.plugin_id, current.created_at)
        for row in history:
            if (row.id, row.organization_id, row.plugin_id, row.created_at) != identity:
                return {"history": ()}
            if row.valid_from_at != (row.updated_at or row.created_at):
                return {"history": ()}
        return {"history": tuple(history)}

    @result_instance("history", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("used", dict, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Check contiguous transitions and record the first use of each release across handovers")
    async def transitions_aspect(self, params: InspectRemovalScopeParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        history = cast(tuple[OrganizationPluginCoreEntity, ...], state["history"])
        used: dict[str, datetime] = {}
        for previous, row in pairwise(history):
            if previous.valid_to_at != row.valid_from_at or previous.valid_from_at >= row.valid_from_at:
                return {"history": (), "used": {}}
            switched = previous.plugin_version_id != row.plugin_version_id
            if previous.state.current_state == "removing":
                # Worker pickups append history without changing the state or the selected release.
                valid = not switched and row.state.current_state == "removing"
            elif switched:
                valid = (row.operation, previous.state.current_state, row.state.current_state) == (
                    "ControlledHandoverAction", "enabled", "enabled",
                )
            else:
                valid = previous.state.can_transition(row.state.current_state)
            if not valid:
                return {"history": (), "used": {}}
            if row.state.current_state in ("enabled", "disabled"):
                if not used and row.operation != "DeployAndInstallAction":
                    return {"history": (), "used": {}}
                # A rollback can select a release again. Its first deployment must precede both uses.
                used.setdefault(row.plugin_version_id, row.valid_from_at)
        return {"history": history, "used": used}

    @result_instance("history", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("used", dict, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Require evidence of completed cleanup for any previous successful installation")
    async def ownership_aspect(self, params: InspectRemovalScopeParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        installation = cast(tuple[OrganizationPluginCoreEntity, ...], state["history"])
        if not installation:
            return {"history": (), "used": {}}
        current = installation[-1]
        store = cast(PluginRegistryStorageWrapper, connections[REGISTRY])
        earlier = await store.preceding_installations(params.organization, current.plugin_id, params.installation)
        for owner in earlier:
            if owner.state.current_state != "removed" or owner.updated_at is None or owner.updated_at >= current.created_at:
                return {"history": (), "used": {}}
            history = await store.installation_intervals(params.organization, UUID(owner.id))
            if (not history or history[0].valid_from_at != owner.created_at
                    or (history[-1].valid_to_at, history[-1].state.current_state, history[-1].valid_from_at)
                    != (None, "removed", owner.updated_at)
                    or any(left.valid_to_at != right.valid_from_at for left, right in pairwise(history))):
                return {"history": (), "used": {}}
            # A failed attempt can be dropped. A release that served the organization must have a settled scope.
            owned = {r.plugin_version_id for r in history if r.state.current_state in ("enabled", "disabled")}
            if owned:
                settled = await store.removal_scopes(params.organization, UUID(owner.id))
                if (len(history) < 2 or history[-2].state.current_state != "removing"
                        or {s.plugin_version.id for s in settled} != owned):
                    return {"history": (), "used": {}}
            elif len(history) < 2 or history[-2].state.current_state != "failed":
                return {"history": (), "used": {}}
        return {"history": installation, "used": state["used"]}

    @result_instance("history", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("used", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("participants", tuple, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Match every participant and caller-supplied epoch to a selected deployment")
    async def participants_aspect(self, params: InspectRemovalScopeParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        store = cast(PluginRegistryStorageWrapper, connections[REGISTRY])
        expected = dict(params.expected_epochs)
        if (len(expected) != len(params.expected_epochs) or not expected.keys() <= set(params.participants)
                or (expected and not params.guard_pid) or any(epoch < 1 for epoch in expected.values())):
            raise ValueError("invalid removal epochs")
        participants = []
        for identity in sorted(set(params.participants)):
            row = await store.removal_installation(params.organization, identity)
            if not row or (row.id, row.organization_id) != (str(identity), str(params.organization)):
                break
            if row.state.current_state not in ("enabled", "disabled"):
                break
            releases = await store.removal_releases(row.plugin_id)
            selected = next((r for r in releases if r.id == row.plugin_version_id), None)
            if not selected or not selected.deployed_at:
                break
            participants.append((row, selected, expected.get(identity, 0)))
        return {"history": state["history"], "used": state["used"], "participants": tuple(participants)}

    @result_instance("history", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("used", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("bindings", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("guarded_writes", bool, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Derive reference roles and database logins from the reviewed wheels")
    async def credentials_aspect(self, params: InspectRemovalScopeParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        wheels = cast(WheelStorage, connections[WHEELS_CONNECTION_KEY])
        bindings = []
        guarded_writes = True
        participants = cast(tuple[tuple[OrganizationPluginCoreEntity, PluginVersionCoreEntity, int], ...], state["participants"])
        for row, selected, epoch in participants:
            owner = selected.plugin.entity
            if not owner:
                break
            wheel = wheels.contents(selected.sha256)
            guarded_writes = guarded_writes and wheel.guarded_writes
            if (wheel.passport.get("id"), wheel.passport.get("name"), wheel.passport.get("version")) != (
                owner.passport_id, owner.name, selected.version,
            ):
                break
            roles: tuple[Literal["owner", "consumer"], ...] = ("owner",) if wheel.references.targets else ()
            if wheel.references.uses:
                roles += ("consumer",)
            if not roles:
                break
            party = ReferenceParticipant(
                params.organization, UUID(row.id), UUID(selected.id), selected.sha256, row.updated_at or row.created_at, roles,
            )
            namespace = schema_name_of(owner.name, selected.version) if "database" in wheel.passport else None
            login = f"plg_{namespace}" if namespace else None
            if (selected.schema_name, selected.database_user) != (namespace, login):
                break
            # A separate store still has to match its reviewed deployment before the installer can supply a binding.
            namespace = None if party.release_id in params.separate_releases else namespace
            bindings.append(RemovalReferenceBinding(party, namespace, epoch))
        return {"history": state["history"], "used": state["used"], "bindings": tuple(bindings),
                "guarded_writes": guarded_writes}

    @result_instance("history", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("used", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("bindings", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("guarded_writes", bool, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Check managed admission epochs and require separate holds for a guarded inspection")
    async def admissions_aspect(self, params: InspectRemovalScopeParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        store = cast(PluginRegistryStorageWrapper, connections[REGISTRY])
        bindings = []
        for binding in cast(tuple[RemovalReferenceBinding, ...], state["bindings"]):
            party, namespace, epoch = binding.participant, binding.namespace, binding.epoch
            if namespace:
                gates = await store.reference_gates(namespace, params.organization)
                if (len(gates) != 1 or gates[0].organization_plugin_id != party.installation_id
                        or gates[0].state.current_state != "open" or gates[0].admission_epoch < 1
                        or epoch not in (0, gates[0].admission_epoch)):
                    break
                epoch = gates[0].admission_epoch
            elif params.guard_pid and not epoch:
                break
            bindings.append(RemovalReferenceBinding(party, namespace, epoch))
        # Count the original request, including duplicates. A verified subset never authorizes a removal.
        complete = len(bindings) == len(params.participants)
        return {"history": state["history"], "used": state["used"],
                "bindings": tuple(bindings) if complete else (), "guarded_writes": state["guarded_writes"] and complete}

    @result_instance("cutoff", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("used", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("bindings", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("guarded_writes", bool, required=True)  # type: ignore[untyped-decorator]
    @result_instance("passport_id", str, required=True)  # type: ignore[untyped-decorator]
    @result_instance("deployments", tuple, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Reconcile each deployment with the original authority, first use and immutable wheel")
    async def deployments_aspect(self, params: InspectRemovalScopeParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        store = cast(PluginRegistryStorageWrapper, connections[REGISTRY])
        wheels = cast(WheelStorage, connections[WHEELS_CONNECTION_KEY])
        history = cast(tuple[OrganizationPluginCoreEntity, ...], state["history"])
        used = cast(dict[str, datetime], state["used"])
        guarded_writes = cast(bool, state["guarded_writes"])
        passport_id = ""
        deployments = []
        releases = await store.removal_releases(history[-1].plugin_id) if used else []
        for release in releases:
            owner = release.plugin.entity
            if (owner is None or release.plugin.id != history[-1].plugin_id or release.deployed_at is None
                    or (release.id in used and release.deployed_at > used[release.id])):
                break
            passport_id = owner.passport_id
            contents = wheels.contents(release.sha256)
            passport = contents.passport
            # Only a journal grant can establish the first period of the designated journal.
            origin = "GrantJournalAction" if passport_id == JOURNAL_ID else "RequestInstallAction"
            if (passport.get("name"), passport.get("id"), passport.get("version"), history[0].operation) != (
                owner.name, passport_id, release.version, origin,
            ):
                break
            identity = UUID(release.id)
            if "database" in passport:
                namespace = schema_name_of(owner.name, release.version)
                login = f"plg_{namespace}"
                if (release.schema_name, release.database_user) != (namespace, login):
                    break
                layout = await store.removal_layout(identity)
            else:
                # An external-only wheel has no managed namespace. Never probe an undeclared schema.
                if (release.schema_name, release.database_user) != (None, None):
                    break
                namespace, login, layout = "", "", ()
            declaration = contents.plugin_schema(include_receipts=True)
            external = core_keys(contents.file(passport.get("database", {}).get("foreign_keys")), declaration)
            required = sorted((key.table, f"{','.join(key.columns)}->{key.target}:{','.join(key.references)}") for key in external)
            plan = PlanRemovalBatchesParams(
                release=identity, namespace=namespace, login=login, declaration=declaration, layout=layout,
            )
            deployments.append((release, plan, required))
            if release.id in used:
                guarded_writes = guarded_writes and contents.guarded_writes
        # A foreign or unsupported deployment invalidates even the releases already examined.
        complete = len(deployments) == len(releases)
        return {"deployments": tuple(deployments) if complete else (), "used": used, "passport_id": passport_id,
                "cutoff": tuple(h for h in history if h.state.current_state == "removing"),
                "bindings": state["bindings"], "guarded_writes": guarded_writes}

    @result_instance("cutoff", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("bindings", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("guarded_writes", bool, required=True)  # type: ignore[untyped-decorator]
    @result_instance("passport_id", str, required=True)  # type: ignore[untyped-decorator]
    @result_instance("verified", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("physical", tuple, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Validate every physical layout and reject organization rows outside the installation history")
    async def layout_aspect(self, params: InspectRemovalScopeParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        store = cast(PluginRegistryStorageWrapper, connections[REGISTRY])
        used = cast(dict[str, datetime], state["used"])
        deployments = cast(tuple[tuple[PluginVersionCoreEntity, PlanRemovalBatchesParams, list[tuple[str, str]]], ...], state["deployments"])
        verified = []
        physical: list[RemovalTableCoreEntity] = []
        for release, plan, required in deployments:
            observed = sorted((table.id, key) for table in plan.layout for key in table.core_keys)
            decision = await box.run(PlanRemovalBatchesAction, plan, {})
            if not decision.valid or required != observed:
                break
            managed = release.schema_name is not None
            if release.id not in used:
                # A staged release has no installation interval. Its rows cannot be attributed safely.
                if managed and await store.populated_tables(params.organization, release, decision.tables):
                    break
                continue
            by_name = {item.id: item for item in plan.layout}
            physical.extend(by_name[name] for name in decision.tables)
            verified.append(VerifiedRemovalRelease(
                release=plan.release, wheel_digest=release.sha256, layout_digest=decision.digest, managed=managed,
            ))
        else:
            if len(verified) == len(used) and {str(item.release) for item in verified} == used.keys():
                return {"verified": tuple(verified), "physical": tuple(physical), "passport_id": state["passport_id"],
                        "bindings": state["bindings"], "guarded_writes": state["guarded_writes"], "cutoff": state["cutoff"]}
        return {"verified": (), "physical": (), "passport_id": "", "bindings": (), "guarded_writes": False, "cutoff": ()}

    @result_instance("observed", InspectRemovalScopeResult, required=True)  # type: ignore[untyped-decorator]
    @result_instance("cutoff", tuple, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Check ownership of each admission gate and reserve its deletion until every other table is empty")
    async def gates_aspect(self, params: InspectRemovalScopeParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        refused = {"observed": InspectRemovalScopeResult(operation_id=params.operation_id, verified=False), "cutoff": ()}
        if not state["verified"]:
            return refused
        store = cast(PluginRegistryStorageWrapper, connections[REGISTRY])
        physical = cast(tuple[RemovalTableCoreEntity, ...], state["physical"])
        admissions = tuple(t for t in physical if t.id == "reference_admissions")
        for table in admissions:
            gates = await store.reference_gates(table.namespace, params.organization)
            # A resumed worker may have removed the gate in its final committed batch.
            if params.accepted and not gates:
                continue
            if len(gates) != 1 or gates[0].organization_plugin_id != params.installation:
                return refused
        result = InspectRemovalScopeResult(
            passport_id=cast(str, state["passport_id"]),
            tables=tuple(t for t in physical if t.id != "reference_admissions") + admissions,
            operation_id=params.operation_id, verified=True, releases=cast(tuple[VerifiedRemovalRelease, ...], state["verified"]),
            guarded_writes=cast(bool, state["guarded_writes"]), bindings=cast(tuple[RemovalReferenceBinding, ...], state["bindings"]),
        )
        return {"observed": result, "cutoff": state["cutoff"]}

    @summary_aspect("Match the immutable acceptance record and distinguish actual worker takeovers")
    async def inspection_summary(self, params: InspectRemovalScopeParams, state: BaseState, box: ToolsBox, connections: Connections) -> InspectRemovalScopeResult:
        result = cast(InspectRemovalScopeResult, state["observed"])
        if not params.accepted or not result.verified:
            return result
        refused = InspectRemovalScopeResult(operation_id=params.operation_id, verified=False)
        history = cast(tuple[OrganizationPluginCoreEntity, ...], state["cutoff"])
        if not history or history[0].operation != "RemovePluginAction" or not history[0].author:
            return refused
        invalid_worker = any(
            row.author or row.operation != ("RemovalTakeover" if pos else "RemovalPickup")
            for pos, row in enumerate(history[1:])
        )
        store = cast(PluginRegistryStorageWrapper, connections[REGISTRY])
        scope = await store.removal_scopes(params.organization, params.installation)
        if invalid_worker or not scope or len(scope) != len(result.releases) or not result.guarded_writes:
            return refused
        expected = {(str(s.release), s.wheel_digest, s.layout_digest) for s in result.releases}
        for item in scope:
            if (item.organization_id, item.installation.id, item.created_at, item.updated_at) != (
                params.organization, str(params.installation), history[0].valid_from_at, None,
            ):
                return refused
            expected.discard((str(item.plugin_version.id), item.wheel_digest, item.layout_digest))
        if expected:
            return refused
        return result.model_copy(update={"picked_up": len(history) > 1, "resumed": len(history) > 2})
