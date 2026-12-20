"""Import only the identities proved by the current held domain inventories."""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, cast
from uuid import UUID, uuid5

from pydantic import Field

from aoa.action_machine.domain import AssociationOne, BaseCoreEntity
from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox
from maxitor_plugin_sdk.references.model.protected_reference_core_entity import (
    ProtectedReferenceCoreEntity,
    ProtectedReferenceLifecycle,
)
from maxitor_plugin_sdk.references.model.reference_attachment_core_entity import (
    ReferenceAttachmentCoreEntity,
    ReferenceAttachmentLifecycle,
)
from maxitor_plugin_sdk.references.model.reference_decision_core_entity import ReferenceDecisionCoreEntity
from maxitor_plugin_sdk.references.model.reference_operation_core_entity import (
    ReferenceOperationCoreEntity,
    ReferenceOperationLifecycle,
)
from maxitor_plugin_sdk.references.model.reference_outcome_enum_entity import ReferenceOutcomeEnumEntity
from maxitor_plugin_sdk.references.model.reference_slot_core_entity import ReferenceSlotCoreEntity
from maxitor_plugin_sdk.references.model.reference_source_core_entity import ReferenceSourceCoreEntity
from maxitor_plugin_sdk.references.model.reference_step_enum_entity import ReferenceStepEnumEntity
from maxitor_plugin_sdk.references.model.reference_target_core_entity import ReferenceTargetCoreEntity
from maxitor_plugin_sdk.references.reference_domain_inventory import ReferenceDomainInventoryResult
from maxitor_plugin_sdk.references.reference_inventory import ReferenceInventory
from maxitor_plugin_sdk.references.reference_maintenance_role import ReferenceMaintenanceRole
from maxitor_plugin_sdk.references.reference_slot_import import ReferenceSlotImport
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain
from maxitor_plugin_sdk.references.storage.reference_maintenance_storage import MAINTENANCE
from maxitor_plugin_sdk.references.storage.reference_maintenance_storage_wrapper import (
    ReferenceMaintenanceStorageWrapper,
)


class ApplyReferenceBackfillParams(BaseParams):
    domain: ReferenceDomainInventoryResult = Field(description="Affected published keys and pre-existing slots")
    consumers: tuple[ReferenceDomainInventoryResult, ...] = Field(default=(), description="Verified inventories of existing inbound uses")
    owners: tuple[ReferenceInventory, ...] = Field(default=(), description="Owners that have already protected the exact outbound generations")


class ApplyReferenceBackfillResult(BaseResult):
    targets: int = Field(description="Published lifetimes verified")
    slots: int = Field(description="Existing saved slots accounted for")


@meta(description="Assign stable lifetimes and import protected slots from held domain records", domain=ReferencesDomain)
@check_roles(ReferenceMaintenanceRole)
@connection(ReferenceMaintenanceStorageWrapper, key=MAINTENANCE, description="One local backfill transaction under the exclusive gate")
class ApplyReferenceBackfillAction(BaseAction[ApplyReferenceBackfillParams, ApplyReferenceBackfillResult]):
    @result_instance("records", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("targets", dict, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Fence stale imports and assign a lifetime to each currently published key")
    async def targets_aspect(
        self, params: ApplyReferenceBackfillParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        store = cast(ReferenceMaintenanceStorageWrapper, connections[MAINTENANCE])
        scope = params.domain.scope
        party = scope.participant
        await store.lock_inventory(party.organization_id, party.installation_id)
        gate = await store.reference_admission(party.organization_id, party.installation_id)
        if not gate or gate.state.current_state != "held" or (
            gate.admission_epoch != scope.epoch or gate.maintenance_operation_id != scope.operation_id
        ):
            raise ValueError("stale reference admission")
        records = await store.held_records(party.organization_id)
        known = {
            (t.target_type, t.target_key): t.id for t in records if isinstance(t, ReferenceTargetCoreEntity)
            and t.closed_at is None and t.owner_organization_plugin_id == party.installation_id
        }
        if not known.keys() <= set(params.domain.targets) or len(set(params.domain.targets)) != len(params.domain.targets):
            raise ValueError("reference target inventory mismatch")
        for kind, key in params.domain.targets:
            if (kind, key) in known:
                continue
            lifetime = uuid5(scope.operation_id, f"{party.installation_id}:{kind}:{key}")
            await store.create_reference_target(ReferenceTargetCoreEntity.partial(
                id=lifetime, organization_id=party.organization_id, owner_organization_plugin_id=party.installation_id,
                target_type=kind, target_key=key, closed_at=None, created_at=datetime.now(UTC), updated_at=None,
            ))
            known[kind, key] = lifetime
        return {"records": records, "targets": known}

    @result_instance("records", tuple, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Record the verified existing consumer uses and reject a mismatched or terminal generation")
    async def protections_aspect(
        self, params: ApplyReferenceBackfillParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        store = cast(ReferenceMaintenanceStorageWrapper, connections[MAINTENANCE])
        party = params.domain.scope.participant
        records = cast(tuple[BaseCoreEntity, ...], state["records"])
        targets = cast(dict[tuple[str, str], UUID], state["targets"])
        prior = {(p.consumer_organization_plugin_id, p.reference_attachment_id): p for p in records if isinstance(p, ProtectedReferenceCoreEntity)}
        receipts = {(r.consumer_organization_plugin_id, r.reference_attachment_id) for r in records if isinstance(r, ReferenceDecisionCoreEntity)}
        for peer in params.consumers:
            for link in peer.slots:
                if link.owner != party.installation_id:
                    continue
                b = link.body
                if link.consumer != peer.scope.participant.installation_id or targets.get((b.target.type, b.target.key)) != b.target.lifetime:
                    raise ValueError("unverified reference import")
                old = prior.get((link.consumer, b.generation))
                if old:
                    if old.state.current_state != "confirmed" or (
                        old.reference_target.id, old.reference_source_id, old.reference_slot_id, old.reference_operation_id,
                        old.source_type, old.source_key, old.slot_key, old.relation,
                    ) != (b.target.lifetime, b.source.lifetime, b.slot.id, b.operation_id, b.source.type, b.source.key, b.slot.key, b.relation):
                        raise ValueError("conflicting reference import")
                    continue
                if (link.consumer, b.generation) in receipts:
                    raise ValueError("terminal reference generation")
                now = datetime.now(UTC)
                await store.add_reference_protection(ProtectedReferenceCoreEntity(
                    id=uuid5(b.generation, "protection"), organization_id=party.organization_id,
                    reference_target=AssociationOne(id=b.target.lifetime), consumer_organization_plugin_id=link.consumer,
                    reference_source_id=b.source.lifetime, reference_slot_id=b.slot.id, reference_attachment_id=b.generation,
                    reference_operation_id=b.operation_id, state=ProtectedReferenceLifecycle("confirmed"),
                    source_type=b.source.type, source_key=b.source.key, relation=b.relation, slot_key=b.slot.key,
                    created_at=now, updated_at=None,
                ))
                step, outcome = ReferenceStepEnumEntity.by_code("reserve"), ReferenceOutcomeEnumEntity.by_code("reserved")
                await store.add_reference_decision(ReferenceDecisionCoreEntity(
                    id=uuid5(b.generation, "receipt"), organization_id=party.organization_id,
                    owner_organization_plugin_id=party.installation_id, consumer_organization_plugin_id=link.consumer,
                    reference_operation_id=b.operation_id, reference_attachment_id=b.generation,
                    reference_step=AssociationOne(id=step.code, entity=step), reference_outcome=AssociationOne(id=outcome.code, entity=outcome),
                    request_fingerprint=b.fingerprint(), created_at=now, updated_at=None,
                ))
        return {"records": records}

    @cast(Callable[[Any], Any], result_instance("records", tuple, required=True))
    @cast(Callable[[Any], Any], result_instance("active", dict, required=True))
    @regular_aspect("Require coverage of all active generations and the exact protection from every owner")
    async def coverage_aspect(
        self, params: ApplyReferenceBackfillParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        party = params.domain.scope.participant
        records = cast(tuple[BaseCoreEntity, ...], state["records"])
        active = {a.id: a for a in records if isinstance(a, ReferenceAttachmentCoreEntity) and a.state.current_state == "current"}
        if not active.keys() <= {r.body.generation for r in params.domain.slots}:
            raise ValueError("reference slot inventory mismatch")
        for link in params.domain.slots:
            if link.consumer != party.installation_id or not any(
                owner.participant.installation_id == link.owner and link.evidence() in owner.protections for owner in params.owners
            ):
                raise ValueError("missing owner protection")
        return {"records": records, "active": active}

    @cast(Callable[[Any], Any], result_instance("imports", tuple, required=True))
    @regular_aspect("Reconcile saved slots with their original writes and prepare the missing generations")
    async def slots_aspect(
        self, params: ApplyReferenceBackfillParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        party = params.domain.scope.participant
        records = cast(tuple[BaseCoreEntity, ...], state["records"])
        active = cast(dict[UUID, ReferenceAttachmentCoreEntity], state["active"])
        sources = {s.id: s for s in records if isinstance(s, ReferenceSourceCoreEntity)}
        slots = {s.id: s for s in records if isinstance(s, ReferenceSlotCoreEntity)}
        operations = {s.id: s for s in records if isinstance(s, ReferenceOperationCoreEntity)}
        imports = []
        for link in params.domain.slots:
            b = link.body
            saved = active.get(b.generation)
            source = sources.get(b.source.lifetime)
            if source and (source.source_key, source.source_type, source.closed_at) != (b.source.key, b.source.type, None):
                raise ValueError("conflicting reference source")
            if saved:
                slot = slots.get(b.slot.id)
                origin = operations.get(b.operation_id)
                if not source or not slot or not origin:
                    raise ValueError("incomplete reference slot")
                if (saved.reference_slot.id, slot.reference_source.id) != (slot.id, source.id):
                    raise ValueError("incomplete reference slot")
                expected_slot = (b.slot.version + 1, b.relation, b.slot.key)
                expected_owner = (b.target.lifetime, link.owner, link.owner_passport_id, b.target.key, b.target.type)
                if (
                    (slot.slot_version, slot.relation, slot.slot_key) != expected_slot
                    or (origin.request_fingerprint, origin.subject_reference_attachment.id) != (b.fingerprint(), b.generation)
                    or (saved.reference_target_id, saved.owner_organization_plugin_id, saved.owner_passport_id,
                        saved.target_key, saved.target_type) != expected_owner
                ):
                    raise ValueError("conflicting reference slot")
                continue
            now = datetime.now(UTC)
            if not source:
                source = ReferenceSourceCoreEntity.partial(
                    id=b.source.lifetime, organization_id=party.organization_id, consumer_organization_plugin_id=link.consumer,
                    source_key=b.source.key, source_type=b.source.type, closed_at=None, created_at=now,
                )
                sources[source.id] = source
            imports.append((link, source, now))
        return {"imports": tuple(imports)}

    @summary_aspect("Persist only the missing verified slots in the held transaction")
    async def slots_summary(
        self, params: ApplyReferenceBackfillParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> ApplyReferenceBackfillResult:
        store = cast(ReferenceMaintenanceStorageWrapper, connections[MAINTENANCE])
        party = params.domain.scope.participant
        imports = cast(tuple[tuple[ReferenceSlotImport, ReferenceSourceCoreEntity, datetime], ...], state["imports"])
        for link, source, now in imports:
            b = link.body
            await store.import_slot(
                source,
                ReferenceSlotCoreEntity.partial(
                    id=b.slot.id, organization_id=party.organization_id, reference_source=AssociationOne(id=source.id),
                    relation=b.relation, slot_key=b.slot.key, slot_version=b.slot.version + 1, created_at=now,
                ),
                ReferenceAttachmentCoreEntity.partial(
                    id=b.generation, organization_id=party.organization_id, reference_slot=AssociationOne(id=b.slot.id),
                    owner_organization_plugin_id=link.owner, owner_passport_id=link.owner_passport_id,
                    target_type=b.target.type, target_key=b.target.key, reference_target_id=b.target.lifetime,
                    state=ReferenceAttachmentLifecycle("current"), created_at=now,
                ),
                ReferenceOperationCoreEntity.partial(
                    id=b.operation_id, organization_id=party.organization_id, organization_code=link.organization_code,
                    reference_slot=AssociationOne(id=b.slot.id), subject_reference_attachment=AssociationOne(id=b.generation),
                    reference_action=AssociationOne(id="attach"), expected_slot_version=b.slot.version,
                    request_fingerprint=b.fingerprint(), state=ReferenceOperationLifecycle("saved"), retry_count=0,
                    resulting_slot_version=b.slot.version + 1, created_at=now,
                ),
            )
        return ApplyReferenceBackfillResult(targets=len(params.domain.targets), slots=len(params.domain.slots))
