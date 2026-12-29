"""Inspect a guarded registry snapshot without starting cleanup or writing review state."""

from datetime import datetime
from itertools import pairwise
from typing import Any, Literal, cast
from uuid import UUID

from maxitor.core.datamodel.plugins.removal_table_core_entity import RemovalTableCoreEntity
from maxitor.core.plugins.actions.plan_removal_batches_action import PlanRemovalBatchesAction, PlanRemovalBatchesParams
from maxitor.core.plugins.core_keys import core_keys
from maxitor.core.plugins.entities import OrganizationPluginCoreEntity
from maxitor.core.plugins.installer_role import InstallerRole
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.removal_reference_binding import RemovalReferenceBinding
from maxitor.core.plugins.schema_name import schema_name_of
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY
from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import PluginRegistryStorageWrapper
from maxitor.core.plugins.storage.wheel_storage import WHEELS_CONNECTION_KEY, WheelStorage
from maxitor.core.plugins.verified_removal_release import VerifiedRemovalRelease
from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID
from maxitor_plugin_sdk.references.reference_inventory import ReferenceInventory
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


class InspectRemovalScopeParams(BaseParams):
    organization: UUID = Field(description="Organization under review")
    installation: UUID = Field(description="Stable installation identity")
    release: UUID = Field(description="Currently selected release")
    operation_id: UUID = Field(description="Correlation identity for this observation")
    accepted: bool = Field(default=False, description="Reconcile a frozen removal instead of preparing a review")
    participants: tuple[UUID, ...] = Field(default=(), description="Affected installation IDs in this organization")
    expected_epochs: tuple[tuple[UUID, int], ...] = Field(default=(), description="Admissions acquired for this operation")
    guard_pid: int | None = Field(default=None, gt=0, description="Dedicated registry backend for final inspection")
    separate_releases: frozenset[UUID] = Field(
        default=frozenset(), exclude=True, repr=False, description="Reference stores bound by the installer only",
    )


class InspectRemovalScopeResult(BaseResult):
    operation_id: UUID = Field(description="Echo of the inspection identity")
    tables: tuple[RemovalTableCoreEntity, ...] = Field(default=(), exclude=True, repr=False, description="Local physical order")
    resumed: bool = Field(default=False, exclude=True, description="A takeover was recorded after the initial pickup")
    passport_id: str = Field(default="", exclude=True, description="Installer-verified plugin identity")
    picked_up: bool = Field(default=False, exclude=True, description="A first pickup was recorded")
    bindings: tuple[RemovalReferenceBinding, ...] = Field(
        default=(), exclude=True, repr=False, description="Installer-local connection choices",
    )
    inventories: tuple[ReferenceInventory, ...] = Field(default=(), repr=False, description="Private paired SDK evidence")
    epochs: tuple[tuple[UUID, int], ...] = Field(default=(), repr=False, description="Independent admission observations")
    verified: bool = Field(description="Whether every relevant release is accounted for")
    guarded_writes: bool = Field(default=False, description="All affected releases declare the installation write check")
    worker_ready: bool = Field(default=False, description="Paired installer can resume accepted removals")
    releases: tuple[VerifiedRemovalRelease, ...] = Field(default=(), description="Complete scope or no evidence")


@meta(description="Verify ownership of every managed copy before accepting removal", domain=PluginsDomain)
@check_roles(InstallerRole)
@connection(PluginRegistryStorageWrapper, key=REGISTRY, description="Read-only installer snapshot")
@connection(WheelStorage, key=WHEELS_CONNECTION_KEY, description="Immutable reviewed packages")
@depends(PlanRemovalBatchesAction, mode=UseCase.extend, description="Validate all physical layouts before acceptance")
class InspectRemovalScopeAction(BaseAction[InspectRemovalScopeParams, InspectRemovalScopeResult]):
    """An incomplete inventory cannot authorize any part of an installation."""

    @result_instance("cutoff", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("selection", OrganizationPluginCoreEntity, required=False)  # type: ignore[untyped-decorator]
    @result_instance("origin", str, required=True)  # type: ignore[untyped-decorator]
    @result_instance("used", dict, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Reconcile the selected release with every contiguous interval and committed switch")
    async def history_aspect(self, params: InspectRemovalScopeParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        _ = state, box
        store = cast(PluginRegistryStorageWrapper, connections[REGISTRY])
        current = await store.removal_installation(params.organization, params.installation)
        allowed = ("removing",) if params.accepted else ("enabled", "disabled")
        if (current is None or current.state.current_state not in allowed
                or current.id != str(params.installation) or current.organization_id != str(params.organization)
                or current.plugin_version_id != str(params.release)):
            return {"selection": None, "origin": "", "used": {}, "cutoff": ()}
        history = await store.installation_intervals(params.organization, params.installation)
        if (not history or history[0].state.current_state != "installing"
                or history[0].operation not in ("RequestInstallAction", "GrantJournalAction") or history[0].valid_from_at != current.created_at):
            return {"selection": None, "origin": "", "used": {}, "cutoff": ()}
        used: dict[str, datetime] = {}
        previous = None
        for row in history:
            if (row.id != current.id or row.organization_id != current.organization_id or row.plugin_id != current.plugin_id
                    or row.created_at != current.created_at or row.valid_from_at != (row.updated_at or row.created_at)):
                break
            if previous is not None:
                if previous.valid_to_at != row.valid_from_at or previous.valid_from_at >= row.valid_from_at:
                    break
                switched = previous.plugin_version_id != row.plugin_version_id
                valid = (
                    row.operation == "ControlledHandoverAction" and previous.state.current_state == "enabled"
                    and row.state.current_state == "enabled"
                ) if switched else previous.state.can_transition(row.state.current_state)
                if previous.state.current_state == "removing":
                    valid = not switched and row.state.current_state == "removing"
                if not valid:
                    break
            if row.state.current_state in ("enabled", "disabled"):
                if not used and row.operation != "DeployAndInstallAction":
                    break
                used.setdefault(row.plugin_version_id, row.valid_from_at)
            previous = row
        else:
            last = history[-1]
            if (last.valid_to_at is None and last.plugin_version_id == current.plugin_version_id
                    and last.state.current_state == current.state.current_state and last.updated_at == current.updated_at):
                cutoff = tuple(h for h in history if h.state.current_state == "removing")
                return {"selection": current, "origin": history[0].operation, "used": used, "cutoff": cutoff}
        return {"selection": None, "origin": "", "used": {}, "cutoff": ()}

    @result_instance("origin", str, required=True)  # type: ignore[untyped-decorator]
    @result_instance("used", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("cutoff", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("selection", OrganizationPluginCoreEntity, required=False)  # type: ignore[untyped-decorator]
    @regular_aspect("Require evidence of completed cleanup for any previous successful installation")
    async def ownership_aspect(self, params: InspectRemovalScopeParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        _ = box
        current = cast(OrganizationPluginCoreEntity | None, state["selection"])
        if current is None:
            return {"selection": None, "origin": "", "used": {}, "cutoff": ()}
        store = cast(PluginRegistryStorageWrapper, connections[REGISTRY])
        earlier = await store.preceding_installations(params.organization, current.plugin_id, params.installation)
        for owner in earlier:
            if owner.state.current_state != "removed" or owner.updated_at is None or owner.updated_at >= current.created_at:
                return {"selection": None, "origin": "", "used": {}, "cutoff": ()}
            history = await store.installation_intervals(params.organization, UUID(owner.id))
            if (not history or history[0].valid_from_at != owner.created_at
                    or (history[-1].valid_to_at, history[-1].state.current_state, history[-1].valid_from_at)
                    != (None, "removed", owner.updated_at)
                    or any(left.valid_to_at != right.valid_from_at for left, right in pairwise(history))):
                return {"selection": None, "origin": "", "used": {}, "cutoff": ()}
            owned = {r.plugin_version_id for r in history if r.state.current_state in ("enabled", "disabled")}
            if owned:
                settled = await store.removal_scopes(params.organization, UUID(owner.id))
                if (len(history) < 2 or history[-2].state.current_state != "removing"
                        or {s.plugin_version.id for s in settled} != owned):
                    return {"selection": None, "origin": "", "used": {}, "cutoff": ()}
            elif len(history) < 2 or history[-2].state.current_state != "failed":
                return {"selection": None, "origin": "", "used": {}, "cutoff": ()}
        return {"selection": current, "origin": state["origin"], "used": state["used"], "cutoff": state["cutoff"]}

    @result_instance("cutoff", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("selection", OrganizationPluginCoreEntity, required=False)  # type: ignore[untyped-decorator]
    @result_instance("origin", str, required=True)  # type: ignore[untyped-decorator]
    @result_instance("used", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("bindings", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("guarded_writes", bool, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Resolve participant logins from reviewed releases independently of running processes")
    async def participants_aspect(self, params: InspectRemovalScopeParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        store = cast(PluginRegistryStorageWrapper, connections[REGISTRY])
        wheels = cast(WheelStorage, connections[WHEELS_CONNECTION_KEY])
        bindings = []
        guarded_writes = True
        expected = dict(params.expected_epochs)
        if (len(expected) != len(params.expected_epochs) or not expected.keys() <= set(params.participants)
                or (expected and not params.guard_pid) or any(epoch < 1 for epoch in expected.values())):
            raise ValueError("invalid removal epochs")
        for identity in sorted(set(params.participants)):
            row = await store.removal_installation(params.organization, identity)
            if (not row or row.id != str(identity) or row.organization_id != str(params.organization)
                    or row.state.current_state not in ("enabled", "disabled")):
                break
            releases = await store.removal_releases(row.plugin_id)
            selected = next((r for r in releases if r.id == row.plugin_version_id), None)
            if not selected or not selected.deployed_at or not selected.plugin.entity:
                break
            wheel = wheels.contents(selected.sha256)
            guarded_writes = guarded_writes and wheel.guarded_writes
            owner = selected.plugin.entity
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
                params.organization, identity, UUID(selected.id), selected.sha256, row.updated_at or row.created_at, roles,
            )
            namespace = schema_name_of(owner.name, selected.version) if "database" in wheel.passport else None
            login = f"plg_{namespace}" if namespace else None
            if (selected.schema_name, selected.database_user) != (namespace, login):
                break
            epoch = expected.get(identity, 0)
            namespace = None if party.release_id in params.separate_releases else namespace
            if namespace:
                gates = await store.reference_gates(namespace, params.organization)
                if (len(gates) != 1 or gates[0].organization_plugin_id != identity
                        or gates[0].state.current_state != "open" or gates[0].admission_epoch < 1
                        or epoch not in (0, gates[0].admission_epoch)):
                    break
                epoch = gates[0].admission_epoch
            elif params.guard_pid and not epoch:
                break
            bindings.append(RemovalReferenceBinding(party, namespace, epoch))
        complete = len(bindings) == len(params.participants)
        return {"selection": state["selection"], "origin": state["origin"], "used": state["used"], "cutoff": state["cutoff"],
                "bindings": tuple(bindings) if complete else (), "guarded_writes": guarded_writes and complete}

    @result_instance("observed", InspectRemovalScopeResult, required=True)  # type: ignore[untyped-decorator]
    @result_instance("cutoff", tuple, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Compare reviewed packages with every deployed copy and reconstruct their deletion order")
    async def layout_aspect(
        self, params: InspectRemovalScopeParams, state: BaseState, box: ToolsBox, connections: Connections,
    ) -> dict[str, Any]:
        refused = {"observed": InspectRemovalScopeResult(operation_id=params.operation_id, verified=False), "cutoff": ()}
        current = cast(OrganizationPluginCoreEntity | None, state["selection"])
        if current is None or not state["used"]:
            return refused
        store = cast(PluginRegistryStorageWrapper, connections[REGISTRY])
        wheels = cast(WheelStorage, connections[WHEELS_CONNECTION_KEY])
        releases = await store.removal_releases(current.plugin_id)
        used = cast(dict[str, datetime], state["used"])
        guarded_writes = cast(bool, state["guarded_writes"])
        verified = []
        physical: list[RemovalTableCoreEntity] = []
        passport_id = ""
        for release in releases:
            owner = release.plugin.entity
            if (owner is None or release.plugin.id != current.plugin_id or release.deployed_at is None
                    or (release.id in used and release.deployed_at > used[release.id])):
                break
            passport_id = owner.passport_id
            contents = wheels.contents(release.sha256)
            passport = contents.passport
            if (passport.get("name"), passport.get("id"), passport.get("version"), state["origin"]) != (
                owner.name, passport_id, release.version, "GrantJournalAction" if passport_id == JOURNAL_ID else "RequestInstallAction"
            ):
                break
            managed = "database" in passport
            namespace = schema_name_of(owner.name, release.version) if managed else None
            login = f"plg_{namespace}" if namespace else None
            if (release.schema_name, release.database_user) != (namespace, login):
                break
            identity = UUID(release.id)
            layout = await store.removal_layout(identity) if managed else ()
            declaration = contents.plugin_schema(include_receipts=True)
            external = core_keys(contents.file(passport.get("database", {}).get("foreign_keys")), declaration)
            required = sorted((key.table, f"{','.join(key.columns)}->{key.target}:{','.join(key.references)}") for key in external)
            observed = sorted((table.id, key) for table in layout for key in table.core_keys)
            decision = await box.run(PlanRemovalBatchesAction, PlanRemovalBatchesParams(
                release=identity, namespace=namespace or "", login=login or "",
                declaration=declaration, layout=layout,
            ), {})
            if not decision.valid or required != observed:
                break
            if release.id not in used:
                if managed and await store.populated_tables(params.organization, release, decision.tables):
                    break
                continue
            guarded_writes = guarded_writes and contents.guarded_writes
            if "reference_admissions" in decision.tables and namespace:
                gates = await store.reference_gates(namespace, params.organization)
                if not (params.accepted and not gates) and (
                    len(gates) != 1 or gates[0].organization_plugin_id != params.installation
                ):
                    break
            by_name = {item.id: item for item in layout}
            physical.extend(by_name[name] for name in decision.tables)
            verified.append(VerifiedRemovalRelease(
                release=identity, wheel_digest=release.sha256, layout_digest=decision.digest, managed=managed,
            ))
        else:
            if len(verified) == len(used) and {str(item.release) for item in verified} == used.keys():
                result = InspectRemovalScopeResult(
                    passport_id=passport_id, tables=tuple(t for t in physical if t.id != "reference_admissions")
                    + tuple(t for t in physical if t.id == "reference_admissions"),
                    operation_id=params.operation_id, verified=True, releases=tuple(verified), guarded_writes=guarded_writes,
                    bindings=cast(tuple[RemovalReferenceBinding, ...], state["bindings"]),
                )
                return {"observed": result, "cutoff": state["cutoff"]}
        return refused

    @summary_aspect("Match the immutable acceptance record and distinguish actual worker takeovers")
    async def inspection_summary(
        self, params: InspectRemovalScopeParams, state: BaseState, box: ToolsBox, connections: Connections,
    ) -> InspectRemovalScopeResult:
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
