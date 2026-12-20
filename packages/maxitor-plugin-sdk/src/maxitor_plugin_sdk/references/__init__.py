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
    from maxitor_plugin_sdk.references.actions.read_reference_candidates_action import (
        ReadReferenceCandidatesAction,
        ReadReferenceCandidatesParams,
        ReadReferenceCandidatesResult,
    )
    from maxitor_plugin_sdk.references.actions.read_reference_source_visibility_action import (
        ReadReferenceSourceVisibilityAction,
        ReadReferenceSourceVisibilityParams,
        ReadReferenceSourceVisibilityResult,
        ReferenceSourceAccessParams,
        ReferenceSourceAccessResult,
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
    from maxitor_plugin_sdk.references.routes import reference_refusal, register_reference_routes
    from maxitor_plugin_sdk.references.storage.reference_owner_storage import OWNER, ReferenceOwnerStorage
    from maxitor_plugin_sdk.references.storage.reference_owner_storage_wrapper import (
        OWNER_ENTITIES,
        ReferenceOwnerStorageWrapper,
    )

    __all__ += [
        "OWNER",
        "OWNER_ENTITIES",
        "CancelReferenceAction",
        "CancelReferenceParams",
        "CancelReferenceResult",
        "CheckReferenceAccessAction",
        "ConfirmReferenceAction",
        "ConfirmReferenceParams",
        "ConfirmReferenceResult",
        "GuardReferenceRemovalAction",
        "GuardReferenceRemovalParams",
        "GuardReferenceRemovalResult",
        "OpenReferenceTargetAction",
        "OpenReferenceTargetParams",
        "OpenReferenceTargetResult",
        "ReadReferenceCandidatesAction",
        "ReadReferenceCandidatesParams",
        "ReadReferenceCandidatesResult",
        "ReadReferenceSourceVisibilityAction",
        "ReadReferenceSourceVisibilityParams",
        "ReadReferenceSourceVisibilityResult",
        "ReferenceAccessParams",
        "ReferenceAccessResult",
        "ReferenceOwnerStorage",
        "ReferenceOwnerStorageWrapper",
        "ReferenceSourceAccessParams",
        "ReferenceSourceAccessResult",
        "ReferenceStatusAction",
        "ReferenceStatusParams",
        "ReferenceStatusResult",
        "ReleaseReferenceAction",
        "ReleaseReferenceParams",
        "ReleaseReferenceResult",
        "ReserveReferenceAction",
        "ReserveReferenceParams",
        "ReserveReferenceResult",
        "ResolveReferenceTargetAction",
        "ResolveReferenceTargetParams",
        "ResolveReferenceTargetResult",
        "reference_refusal",
        "register_reference_routes",
    ]
