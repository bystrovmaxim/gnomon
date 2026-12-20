"""Public contracts for protected references between independently installed plugins."""

from importlib.util import find_spec
from typing import TYPE_CHECKING

from maxitor_plugin_sdk.plugin_requirements import REFERENCE_SDK
from maxitor_plugin_sdk.references.declarations import reference_declarations, reference_status, target_compatible
from maxitor_plugin_sdk.references.model.protected_reference_core_entity import (
    ProtectedReferenceCoreEntity,
    ProtectedReferenceLifecycle,
)
from maxitor_plugin_sdk.references.model.reference_admission_core_entity import (
    ReferenceAdmissionCoreEntity,
    ReferenceAdmissionLifecycle,
)
from maxitor_plugin_sdk.references.model.reference_decision_core_entity import ReferenceDecisionCoreEntity
from maxitor_plugin_sdk.references.model.reference_repair_attempt_core_entity import ReferenceRepairAttemptCoreEntity
from maxitor_plugin_sdk.references.model.reference_target_core_entity import ReferenceTargetCoreEntity
from maxitor_plugin_sdk.references.reference_auth_coordinator import ReferenceAuthCoordinator
from maxitor_plugin_sdk.references.reference_body import ReferenceBody
from maxitor_plugin_sdk.references.reference_candidate import ReferenceCandidate
from maxitor_plugin_sdk.references.reference_candidates_request import ReferenceCandidatesRequest
from maxitor_plugin_sdk.references.reference_declarations import ReferenceDeclarations
from maxitor_plugin_sdk.references.reference_object import ReferenceObject
from maxitor_plugin_sdk.references.reference_panel import ReferencePanel
from maxitor_plugin_sdk.references.reference_refusal_error import ReferenceRefusalError
from maxitor_plugin_sdk.references.reference_settlement import ReferenceSettlement
from maxitor_plugin_sdk.references.reference_slot import ReferenceSlot
from maxitor_plugin_sdk.references.reference_sources_request import ReferenceSourcesRequest
from maxitor_plugin_sdk.references.reference_status_request import ReferenceStatusRequest
from maxitor_plugin_sdk.references.reference_target_request import ReferenceTargetRequest
from maxitor_plugin_sdk.references.reference_use import ReferenceUse
from maxitor_plugin_sdk.references.reference_user import ReferenceUser
from maxitor_plugin_sdk.references.verified_reference_scope import VerifiedReferenceScope
from maxitor_plugin_sdk.references.visible_reference_source import VisibleReferenceSource

__all__ = [
    "REFERENCE_SDK",
    "ProtectedReferenceCoreEntity",
    "ProtectedReferenceLifecycle",
    "ReferenceAdmissionCoreEntity",
    "ReferenceAdmissionLifecycle",
    "ReferenceAuthCoordinator",
    "ReferenceBody",
    "ReferenceCandidate",
    "ReferenceCandidatesRequest",
    "ReferenceDecisionCoreEntity",
    "ReferenceDeclarations",
    "ReferenceObject",
    "ReferencePanel",
    "ReferenceRefusalError",
    "ReferenceRepairAttemptCoreEntity",
    "ReferenceSettlement",
    "ReferenceSlot",
    "ReferenceSourcesRequest",
    "ReferenceStatusRequest",
    "ReferenceTargetCoreEntity",
    "ReferenceTargetRequest",
    "ReferenceUse",
    "ReferenceUser",
    "VerifiedReferenceScope",
    "VisibleReferenceSource",
    "reference_declarations",
    "reference_status",
    "target_compatible",
]

# An author checking a passport offline does not need the PostgreSQL runtime.
if TYPE_CHECKING or find_spec("asyncpg") is not None:
    from maxitor_plugin_sdk.references.actions.attach_reference_action import (
        AttachReferenceAction,
        AttachReferenceParams,
        AttachReferenceResult,
    )
    from maxitor_plugin_sdk.references.actions.cancel_reference_action import (
        CancelReferenceAction,
        CancelReferenceParams,
        CancelReferenceResult,
    )
    from maxitor_plugin_sdk.references.actions.check_reference_access_action import (
        CheckReferenceAccessAction,
        ReferenceAccessParams,
        ReferenceAccessResult,
    )
    from maxitor_plugin_sdk.references.actions.confirm_reference_action import (
        ConfirmReferenceAction,
        ConfirmReferenceParams,
        ConfirmReferenceResult,
    )
    from maxitor_plugin_sdk.references.actions.detach_reference_action import (
        DetachReferenceAction,
        DetachReferenceParams,
        DetachReferenceResult,
    )
    from maxitor_plugin_sdk.references.actions.guard_reference_removal_action import (
        GuardReferenceRemovalAction,
        GuardReferenceRemovalParams,
        GuardReferenceRemovalResult,
    )
    from maxitor_plugin_sdk.references.actions.open_reference_target_action import (
        OpenReferenceTargetAction,
        OpenReferenceTargetParams,
        OpenReferenceTargetResult,
    )
    from maxitor_plugin_sdk.references.actions.open_saved_reference_action import (
        OpenSavedReferenceAction,
        OpenSavedReferenceParams,
        OpenSavedReferenceResult,
    )
    from maxitor_plugin_sdk.references.actions.read_reference_candidates_action import (
        ReadReferenceCandidatesAction,
        ReadReferenceCandidatesParams,
        ReadReferenceCandidatesResult,
    )
    from maxitor_plugin_sdk.references.actions.read_reference_evidence_action import (
        ReadReferenceEvidenceAction,
        ReadReferenceEvidenceParams,
        ReadReferenceEvidenceResult,
    )
    from maxitor_plugin_sdk.references.actions.read_reference_source_visibility_action import (
        ReadReferenceSourceVisibilityAction,
        ReadReferenceSourceVisibilityParams,
        ReadReferenceSourceVisibilityResult,
    )
    from maxitor_plugin_sdk.references.actions.reconcile_reference_action import (
        ReconcileReferenceAction,
        ReconcileReferenceParams,
        ReconcileReferenceResult,
    )
    from maxitor_plugin_sdk.references.actions.reference_status_action import (
        ReferenceStatusAction,
        ReferenceStatusParams,
        ReferenceStatusResult,
    )
    from maxitor_plugin_sdk.references.actions.release_reference_action import (
        ReleaseReferenceAction,
        ReleaseReferenceParams,
        ReleaseReferenceResult,
    )
    from maxitor_plugin_sdk.references.actions.remove_reference_source_action import (
        RemoveReferenceSourceAction,
        RemoveReferenceSourceParams,
        RemoveReferenceSourceResult,
    )
    from maxitor_plugin_sdk.references.actions.replace_reference_action import (
        ReplaceReferenceAction,
        ReplaceReferenceParams,
        ReplaceReferenceResult,
    )
    from maxitor_plugin_sdk.references.actions.reserve_reference_action import (
        ReserveReferenceAction,
        ReserveReferenceParams,
        ReserveReferenceResult,
    )
    from maxitor_plugin_sdk.references.actions.resolve_reference_target_action import (
        ResolveReferenceTargetAction,
        ResolveReferenceTargetParams,
        ResolveReferenceTargetResult,
    )
    from maxitor_plugin_sdk.references.actions.source_access_action import (
        SourceAccessAction,
        SourceAccessParams,
        SourceAccessResult,
    )
    from maxitor_plugin_sdk.references.actions.write_reference_source_action import (
        WriteReferenceSourceAction,
        WriteReferenceSourceParams,
        WriteReferenceSourceResult,
    )
    from maxitor_plugin_sdk.references.model.reference_attachment_core_entity import (
        ReferenceAttachmentCoreEntity,
        ReferenceAttachmentLifecycle,
    )
    from maxitor_plugin_sdk.references.model.reference_operation_core_entity import (
        ReferenceOperationCoreEntity,
        ReferenceOperationLifecycle,
    )
    from maxitor_plugin_sdk.references.model.reference_slot_core_entity import (
        ReferenceSlotCoreEntity,
    )
    from maxitor_plugin_sdk.references.model.reference_source_core_entity import (
        ReferenceSourceCoreEntity,
    )
    from maxitor_plugin_sdk.references.model.reference_step_core_entity import (
        ReferenceStepCoreEntity,
    )
    from maxitor_plugin_sdk.references.reference_bindings import (
        ReferenceBindings,
    )
    from maxitor_plugin_sdk.references.reference_bindings_controller import (
        BINDINGS,
        ReferenceBindingsController,
    )
    from maxitor_plugin_sdk.references.reference_provider import (
        ReferenceProvider,
    )
    from maxitor_plugin_sdk.references.reference_recovery import (
        ReferenceRecovery,
    )
    from maxitor_plugin_sdk.references.routes import reference_refusal, register_reference_routes
    from maxitor_plugin_sdk.references.storage.reference_consumer_storage import (
        CONSUMER,
        ReferenceConsumerStorage,
    )
    from maxitor_plugin_sdk.references.storage.reference_consumer_storage_wrapper import (
        CONSUMER_ENTITIES,
        ReferenceConsumerStorageWrapper,
    )
    from maxitor_plugin_sdk.references.storage.reference_gateway import (
        REFERENCE_GATEWAY,
        ReferenceGateway,
    )
    from maxitor_plugin_sdk.references.storage.reference_owner_storage import OWNER, ReferenceOwnerStorage
    from maxitor_plugin_sdk.references.storage.reference_owner_storage_wrapper import (
        OWNER_ENTITIES,
        ReferenceOwnerStorageWrapper,
    )

    __all__ += [
        "BINDINGS",
        "CONSUMER",
        "CONSUMER_ENTITIES",
        "OWNER",
        "OWNER_ENTITIES",
        "REFERENCE_GATEWAY",
        "AttachReferenceAction",
        "AttachReferenceParams",
        "AttachReferenceResult",
        "CancelReferenceAction",
        "CancelReferenceParams",
        "CancelReferenceResult",
        "CheckReferenceAccessAction",
        "ConfirmReferenceAction",
        "ConfirmReferenceParams",
        "ConfirmReferenceResult",
        "DetachReferenceAction",
        "DetachReferenceParams",
        "DetachReferenceResult",
        "GuardReferenceRemovalAction",
        "GuardReferenceRemovalParams",
        "GuardReferenceRemovalResult",
        "OpenReferenceTargetAction",
        "OpenReferenceTargetParams",
        "OpenReferenceTargetResult",
        "OpenSavedReferenceAction",
        "OpenSavedReferenceParams",
        "OpenSavedReferenceResult",
        "ReadReferenceCandidatesAction",
        "ReadReferenceCandidatesParams",
        "ReadReferenceCandidatesResult",
        "ReadReferenceEvidenceAction",
        "ReadReferenceEvidenceParams",
        "ReadReferenceEvidenceResult",
        "ReadReferenceSourceVisibilityAction",
        "ReadReferenceSourceVisibilityParams",
        "ReadReferenceSourceVisibilityResult",
        "ReconcileReferenceAction",
        "ReconcileReferenceParams",
        "ReconcileReferenceResult",
        "ReferenceAccessParams",
        "ReferenceAccessResult",
        "ReferenceAttachmentCoreEntity",
        "ReferenceAttachmentLifecycle",
        "ReferenceBindings",
        "ReferenceBindingsController",
        "ReferenceConsumerStorage",
        "ReferenceConsumerStorageWrapper",
        "ReferenceGateway",
        "ReferenceOperationCoreEntity",
        "ReferenceOperationLifecycle",
        "ReferenceOwnerStorage",
        "ReferenceOwnerStorageWrapper",
        "ReferenceProvider",
        "ReferenceRecovery",
        "ReferenceSlotCoreEntity",
        "ReferenceSourceCoreEntity",
        "ReferenceStatusAction",
        "ReferenceStatusParams",
        "ReferenceStatusResult",
        "ReferenceStepCoreEntity",
        "ReleaseReferenceAction",
        "ReleaseReferenceParams",
        "ReleaseReferenceResult",
        "RemoveReferenceSourceAction",
        "RemoveReferenceSourceParams",
        "RemoveReferenceSourceResult",
        "ReplaceReferenceAction",
        "ReplaceReferenceParams",
        "ReplaceReferenceResult",
        "ReserveReferenceAction",
        "ReserveReferenceParams",
        "ReserveReferenceResult",
        "ResolveReferenceTargetAction",
        "ResolveReferenceTargetParams",
        "ResolveReferenceTargetResult",
        "SourceAccessAction",
        "SourceAccessParams",
        "SourceAccessResult",
        "WriteReferenceSourceAction",
        "WriteReferenceSourceParams",
        "WriteReferenceSourceResult",
        "reference_refusal",
        "register_reference_routes",
    ]
