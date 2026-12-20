"""Use one read-only selection and queue check before a pause and under the final lock."""

from typing import Any, cast
from uuid import UUID

from maxitor.core.extensions.event_intake import INTAKE, EventIntakeController
from maxitor.core.plugins.actions.check_pending_events_action import (
    CheckPendingEventsAction,
    CheckPendingEventsParams,
    CheckPendingEventsResult,
)
from maxitor.core.plugins.actions.check_reference_change_action import (
    CheckReferenceChangeAction,
    CheckReferenceChangeParams,
)
from maxitor.core.plugins.actions.review_plugin_change_action import (
    ReviewChangeParams,
    ReviewChangeResult,
    ReviewPluginChangeAction,
)
from maxitor.core.plugins.installer_role import InstallerRole
from maxitor.core.plugins.peer_approval import PeerApproval
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY
from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import PluginRegistryStorageWrapper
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


class ReviewHandoverParams(BaseParams):
    organization: UUID = Field(description="Guarded organization")
    installation: str = Field(description="Continuous plugin installation")
    version: str = Field(description="Reviewed replacement release")
    generation: UUID | None = Field(default=None, description="Renewed journal approval when applicable")
    peer_approval: PeerApproval | None = Field(default=None, repr=False, description="Current core approval of a peer")


class ReviewHandoverResult(BaseResult):
    review: ReviewChangeResult = Field(description="Confirmed selection and its prospective effects")
    pending: CheckPendingEventsResult = Field(description="Exact pending inputs and private comparison evidence")


@meta(description="Check the same selection, approval and queue positions at each handover boundary", domain=PluginsDomain)
@depends(CheckReferenceChangeAction, mode=UseCase.extend, description="Verify protected uses in both directions under the same guard")
@check_roles(InstallerRole)
@depends(ReviewPluginChangeAction, mode=UseCase.include, description="Review the exact replacement")
@depends(CheckPendingEventsAction, mode=UseCase.include, description="Protect the changing reader and every affected subscriber")
@connection(PluginRegistryStorageWrapper, key=REGISTRY, description="Caller-owned registry transaction")
@connection(EventIntakeController, key=INTAKE, description="Private read-only pending inspection")
class ReviewHandoverAction(BaseAction[ReviewHandoverParams, ReviewHandoverResult]):
    @result_instance("review", ReviewChangeResult, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Calculate the proposed selection and its effects")
    async def selection_aspect(
        self, params: ReviewHandoverParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        _ = state
        proposal = ReviewChangeParams(
            organization=str(params.organization), installation=params.installation, version=params.version,
            mode="switch", peer_approval=params.peer_approval, generation=str(params.generation) if params.generation else None,
        )
        review = await box.run(ReviewPluginChangeAction, proposal, {REGISTRY: connections[REGISTRY]})
        return {"review": review}

    @summary_aspect("Reject uncertainty before any data copy or authorization change")
    async def queues_summary(
        self, params: ReviewHandoverParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> ReviewHandoverResult:
        review = cast(ReviewChangeResult, state["review"])
        if review.candidate and (
            review.candidate.references.version or any(s.references.version for s in review.selections)
        ):
            protection = await box.run(CheckReferenceChangeAction, CheckReferenceChangeParams(
                organization=params.organization, operation="switch",
                selections=review.selections, candidate=review.candidate,
            ))
            if not protection.allowed:
                raise ValueError(protection.reason)
        pending = await box.run(
            CheckPendingEventsAction,
            CheckPendingEventsParams(organization=params.organization, selections=review.selections, candidate=review.candidate),
            {REGISTRY: connections[REGISTRY], INTAKE: connections[INTAKE]},
        )
        if pending.unavailable:
            raise ValueError("events_unavailable")
        return ReviewHandoverResult(review=review, pending=pending)
