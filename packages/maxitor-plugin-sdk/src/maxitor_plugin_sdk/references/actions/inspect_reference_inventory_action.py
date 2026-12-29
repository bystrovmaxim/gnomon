"""Report evidence from one held release without reading another plugin's store."""

import hashlib
import json
from collections.abc import Callable
from typing import Any, Literal, cast
from uuid import UUID

from pydantic import Field

from aoa.action_machine.domain import BaseCoreEntity
from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox
from maxitor_plugin_sdk.references.model.protected_reference_core_entity import ProtectedReferenceCoreEntity
from maxitor_plugin_sdk.references.model.reference_attachment_core_entity import ReferenceAttachmentCoreEntity
from maxitor_plugin_sdk.references.model.reference_decision_core_entity import ReferenceDecisionCoreEntity
from maxitor_plugin_sdk.references.model.reference_operation_core_entity import ReferenceOperationCoreEntity
from maxitor_plugin_sdk.references.model.reference_repair_attempt_core_entity import ReferenceRepairAttemptCoreEntity
from maxitor_plugin_sdk.references.model.reference_slot_core_entity import ReferenceSlotCoreEntity
from maxitor_plugin_sdk.references.model.reference_source_core_entity import ReferenceSourceCoreEntity
from maxitor_plugin_sdk.references.model.reference_step_core_entity import ReferenceStepCoreEntity
from maxitor_plugin_sdk.references.model.reference_target_core_entity import ReferenceTargetCoreEntity
from maxitor_plugin_sdk.references.reference_inventory import ReferenceInventory
from maxitor_plugin_sdk.references.reference_link_evidence import ReferenceLinkEvidence
from maxitor_plugin_sdk.references.reference_maintenance_role import ReferenceMaintenanceRole
from maxitor_plugin_sdk.references.reference_object import ReferenceObject
from maxitor_plugin_sdk.references.reference_participant import ReferenceParticipant
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain
from maxitor_plugin_sdk.references.storage.reference_maintenance_storage import MAINTENANCE, ReferenceMaintenanceStorage


class InspectReferenceInventoryParams(BaseParams):
    participant: ReferenceParticipant = Field(description="Reviewed installation of the isolated backend")
    operation_id: UUID = Field(description="Operation that stopped admission")
    epoch: int = Field(ge=1, description="Current maintenance epoch")
    mode: Literal["held", "preview", "guarded"] = Field(default="held", description="Source of admission evidence")
    guard_pid: int | None = Field(default=None, gt=0, description="Backend owning both removal and installation keys")


class InspectReferenceInventoryResult(BaseResult):
    inventory: ReferenceInventory = Field(description="Complete private evidence for the affected installation")


@meta(description="Inspect the held installation including terminal and outstanding evidence", domain=ReferencesDomain)
@check_roles(ReferenceMaintenanceRole)
@connection(ReferenceMaintenanceStorage, key=MAINTENANCE, description="The reviewed release's own version login")
class InspectReferenceInventoryAction(BaseAction[InspectReferenceInventoryParams, InspectReferenceInventoryResult]):
    @result_instance("records", tuple, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Verify the maintenance epoch after acquiring the local admission lock")
    async def records_aspect(
        self, params: InspectReferenceInventoryParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        store = cast(ReferenceMaintenanceStorage, connections[MAINTENANCE])
        party = params.participant
        if (params.mode == "guarded") != (params.guard_pid is not None):
            raise ValueError("missing or unexpected caller guard")
        if params.mode != "held":
            async with store.isolated(party, read_only=True):
                if params.guard_pid:
                    await store.verify_caller(party, params.operation_id, params.guard_pid)
                gate = await store.observed_admission(party)
                if (gate.state.current_state != "open" or gate.maintenance_operation_id is not None
                        or gate.admission_epoch != params.epoch):
                    raise ValueError("stale reference admission")
                records = await store.held_records(party.organization_id)
                if params.guard_pid:
                    await store.verify_caller(party, params.operation_id, params.guard_pid)
                return {"records": records}
        async with store.isolated(party):
            admission = await store.reference_admission(party.organization_id, party.installation_id)
            if not admission or admission.state.current_state != "held" or (
                admission.maintenance_operation_id != params.operation_id or admission.admission_epoch != params.epoch
            ):
                raise ValueError("stale reference admission")
            return {"records": await store.held_records(party.organization_id)}

    @result_instance("records", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("ownership", dict, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Bind each live protection to its exact target and preserve all terminal receipts")
    async def owner_aspect(
        self, params: InspectReferenceInventoryParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        records = cast(tuple[BaseCoreEntity, ...], state["records"])
        party = params.participant
        targets = {}
        pending, terminal, protections = [], [], []
        for row in records:
            if isinstance(row, ReferenceTargetCoreEntity | ReferenceDecisionCoreEntity | ReferenceRepairAttemptCoreEntity):
                if row.owner_organization_plugin_id != party.installation_id:
                    raise ValueError("foreign reference owner")
                if isinstance(row, ReferenceTargetCoreEntity) and row.closed_at is None:
                    targets[row.id] = ReferenceObject(type=row.target_type, key=row.target_key, lifetime=row.id)
                else:
                    terminal.append(row.id)
        for row in records:
            if not isinstance(row, ProtectedReferenceCoreEntity):
                continue
            if row.state.current_state in ("released", "cancelled"):
                terminal.append(row.reference_attachment_id)
                continue
            if row.state.current_state == "reserved":
                pending.append(row.reference_attachment_id)
            if row.reference_target.id not in targets:
                raise ValueError("missing live reference target")
            protections.append(ReferenceLinkEvidence(
                owner=party.installation_id, consumer=row.consumer_organization_plugin_id,
                source=ReferenceObject(type=row.source_type, key=row.source_key, lifetime=row.reference_source_id),
                target=targets[row.reference_target.id], relation=row.relation, slot_id=row.reference_slot_id,
                slot_key=row.slot_key, generation=row.reference_attachment_id, operation=row.reference_operation_id,
            ))
        return {"records": records, "ownership": {
            "targets": tuple(targets.values()), "protections": tuple(protections), "pending": pending, "terminal": terminal,
        }}

    @cast(Callable[[Any], Any], result_instance("records", tuple, required=True))
    @cast(Callable[[Any], Any], result_instance("ownership", dict, required=True))
    @cast(Callable[[Any], Any], result_instance("operations", dict, required=True))
    @regular_aspect("Fingerprint the held records and index the saved operations and unfinished steps")
    async def operations_aspect(
        self, params: InspectReferenceInventoryParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        rows = cast(tuple[BaseCoreEntity, ...], state["records"])
        owned = cast(dict[str, Any], state["ownership"])
        pending, terminal = list(owned["pending"]), list(owned["terminal"])
        steps: set[UUID] = set()
        generations = [(key, key) for key in pending]
        releases: list[UUID] = []
        origins = {}
        history = hashlib.sha256()
        for row in rows:
            history.update(type(row).__name__.encode())
            history.update(json.dumps(row.model_dump(mode="json", exclude_unset=True), sort_keys=True).encode())
            if isinstance(row, ReferenceStepCoreEntity) and row.acknowledged_at is None:
                steps.add(cast(UUID, row.reference_attachment.id))
                pending.append(row.id)
                generations.append((row.id, cast(UUID, row.reference_attachment.id)))
                if row.reference_step.id == "release":
                    releases.append(cast(UUID, row.reference_attachment.id))
            if isinstance(row, ReferenceOperationCoreEntity):
                if row.state.current_state == "prepared":
                    pending.append(row.id)
                    generations.append((row.id, cast(UUID, row.subject_reference_attachment.id)))
                else:
                    terminal.append(row.id)
                if row.reference_action.id != "detach":
                    origins[row.subject_reference_attachment.id] = row
        return {"records": rows, "ownership": owned, "operations": {
            "steps": steps, "generations": tuple(generations), "releases": tuple(releases), "origins": origins, "history": history.hexdigest(),
            "pending": tuple(pending), "terminal": tuple(terminal),
        }}

    @summary_aspect("Match each visible generation to its save and report pending removals independently")
    async def inventory_summary(
        self, params: InspectReferenceInventoryParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> InspectReferenceInventoryResult:
        rows = cast(tuple[BaseCoreEntity, ...], state["records"])
        owned = cast(dict[str, Any], state["ownership"])
        operations = cast(dict[str, Any], state["operations"])
        party = params.participant
        sources = {v.id: v for v in rows if isinstance(v, ReferenceSourceCoreEntity)}
        slots = {v.id: v for v in rows if isinstance(v, ReferenceSlotCoreEntity)}
        if any(s.consumer_organization_plugin_id != party.installation_id for s in sources.values()):
            raise ValueError("foreign reference consumer")
        terminal = list(operations["terminal"])
        attachments: list[ReferenceLinkEvidence] = []
        attempts: list[ReferenceLinkEvidence] = []
        for row in rows:
            if not isinstance(row, ReferenceAttachmentCoreEntity):
                continue
            current = row.state.current_state == "current"
            if not current and row.id not in operations["steps"]:
                if row.state.current_state == "proposed":
                    raise ValueError("missing reference settlement evidence")
                terminal.append(row.id)
                continue
            slot = slots[row.reference_slot.id]
            source = sources[slot.reference_source.id]
            origin = operations["origins"].get(row.id)
            if not origin or (current and (origin.state.current_state != "saved" or source.closed_at is not None)):
                raise ValueError("missing reference save evidence")
            (attachments if current else attempts).append(ReferenceLinkEvidence(
                owner=row.owner_organization_plugin_id, consumer=party.installation_id,
                source=ReferenceObject(type=source.source_type, key=source.source_key, lifetime=source.id),
                target=ReferenceObject(type=row.target_type, key=row.target_key, lifetime=row.reference_target_id),
                relation=slot.relation, slot_id=slot.id, slot_key=slot.slot_key, generation=row.id, operation=origin.id,
            ))
        return InspectReferenceInventoryResult(inventory=ReferenceInventory(
            participant=party, operation_id=params.operation_id, epoch=params.epoch, history=operations["history"],
            targets=owned["targets"], protections=owned["protections"], attachments=tuple(attachments),
            pending_links=tuple(attempts), live=tuple(link.generation for link in (*owned["protections"], *attachments)),
            pending_generations=operations["generations"],
            pending=operations["pending"], terminal=tuple(terminal), releases=operations["releases"],
        ))
