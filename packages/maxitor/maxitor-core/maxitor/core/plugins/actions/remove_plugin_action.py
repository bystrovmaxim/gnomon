"""Accept one installation's removal and close its live authority at a single change time."""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, cast
from uuid import UUID, uuid4

from maxitor.core.datamodel.plugins.plugin_removal_scope_core_entity import PluginRemovalScopeCoreEntity
from maxitor.core.errors import ConflictError, OrganizationNotFoundError
from maxitor.core.extensions.event_intake import INTAKE, EventIntakeController, IntakeUnavailableError
from maxitor.core.plugins.actions.administrator import administrator_verdict
from maxitor.core.plugins.actions.apply_event_periods_action import ApplyEventPeriodsAction, ApplyEventPeriodsParams
from maxitor.core.plugins.actions.bind_removal_review_action import BindRemovalReviewAction, BindRemovalReviewParams
from maxitor.core.plugins.actions.check_reference_change_action import (
    CheckReferenceChangeAction,
    CheckReferenceChangeParams,
)
from maxitor.core.plugins.actions.check_removal_review_action import CheckRemovalReviewAction, RemovalConfirmationParams
from maxitor.core.plugins.actions.inspect_plugin_change_action import (
    InspectParams,
    InspectPluginChangeAction,
    InspectResult,
)
from maxitor.core.plugins.actions.inspect_removal_scope_action import InspectRemovalScopeParams
from maxitor.core.plugins.actions.request_install_action import PluginStateResult
from maxitor.core.plugins.actions.review_plugin_removal_action import (
    ReviewPluginRemovalAction,
    ReviewPluginRemovalParams,
)
from maxitor.core.plugins.plugin_removal_started_event import PluginRemovalStartedEvent
from maxitor.core.plugins.plugin_tokens import PLUGIN_TOKENS_CONNECTION_KEY, PluginTokensController
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.removal_inspection_controller import REMOVAL_INSPECTION, RemovalInspectionController
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from maxitor.core.presence.registry import PRESENCE_CONNECTION_KEY, PresenceRegistryController
from maxitor.core.roles import AccountRole
from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.context.ctx_constants import Ctx
from aoa.action_machine.domain import AssociationOne
from aoa.action_machine.intents.access_control import Verdict
from aoa.action_machine.intents.access_decide import access_decide
from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.emits import emits
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.logging import Channel
from aoa.action_machine.model import BaseAction, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


@meta(description="Accept removal of a reviewed organization installation", domain=PluginsDomain)
@check_roles(AccountRole)
@connection(PluginRegistryStorage, key=REGISTRY, description="Dedicated session for the acceptance transaction")
@connection(PresenceRegistryController, key=PRESENCE_CONNECTION_KEY, description="Attached administrator and live revision")
@connection(RemovalInspectionController, key=REMOVAL_INSPECTION, description="Paired installer under the caller's guards")
@connection(PluginTokensController, key=PLUGIN_TOKENS_CONNECTION_KEY, description="Verify the consumed decision")
@connection(EventIntakeController, key=INTAKE, description="Check positions and notify ended recipients")
@depends(CheckRemovalReviewAction, mode=UseCase.include, description="Spend the matching tab review after exact name validation")
@depends(InspectPluginChangeAction, mode=UseCase.include, description="Recompute both selections before accepting")
@depends(CheckReferenceChangeAction, mode=UseCase.include, description="Determine all affected admission keys")
@depends(ReviewPluginRemovalAction, mode=UseCase.include, description="Verify obligations and storage readiness")
@depends(BindRemovalReviewAction, mode=UseCase.include, description="Compare the reviewed consequences")
@depends(ApplyEventPeriodsAction, mode=UseCase.extend, description="Close only the affected authorization periods")
class RemovePluginAction(BaseAction[RemovalConfirmationParams, PluginStateResult]):
    """The installer may start cleanup only after this action has committed the scope and transition."""

    @access_decide("Require active administration in the organization identified by the address")
    @context_requires(Ctx.User.user_id)
    async def administrator_access_decide(
        self, params: RemovalConfirmationParams, box: ToolsBox, connections: Connections, ctx: ContextView,
    ) -> Verdict:
        return await administrator_verdict(connections, params.code, str(ctx.get(Ctx.User.user_id)))

    @result_instance("identity", str, required=True)  # type: ignore[untyped-decorator]
    @result_instance("request", InspectRemovalScopeParams, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Consume the review first and identify the complete set of admission keys")
    async def admission_aspect(
        self, params: RemovalConfirmationParams, state: BaseState, box: ToolsBox, connections: Connections,
    ) -> dict[str, Any]:
        store = cast(PluginRegistryStorage, connections[REGISTRY])
        async with store.read_period(params.code) as org:
            check = await box.run(CheckRemovalReviewAction, params, {
                REGISTRY: store, PRESENCE_CONNECTION_KEY: connections[PRESENCE_CONNECTION_KEY],
            })
            selected = await store.plugin_for(org, params.passport_id)
            if not selected or selected["row_id"] != str(params.installation_id):
                raise ConflictError("stale_review")
            plan = await box.run(InspectPluginChangeAction, InspectParams(
                organization=org, target=selected["version_id"], operation="remove", installation_id=params.installation_id,
            ), {REGISTRY: store, INTAKE: connections[INTAKE], PLUGIN_TOKENS_CONNECTION_KEY: connections[PLUGIN_TOKENS_CONNECTION_KEY]})
            peers = await box.run(CheckReferenceChangeAction, CheckReferenceChangeParams(
                organization=UUID(org), operation="remove", selections=plan.selections, candidate=plan.candidate,
            ))
        return {"identity": check.identity, "request": InspectRemovalScopeParams(
            organization=UUID(org), installation=params.installation_id, release=UUID(selected["version_id"]),
            operation_id=uuid4(), participants=tuple(UUID(key) for key in peers.participants),
        )}

    @result_instance("organization", str, required=True)  # type: ignore[untyped-decorator]
    @result_instance("committed", InspectResult, required=True)  # type: ignore[untyped-decorator]
    @result_instance("changed", datetime, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Hold the admission session through inspection and the atomic publication of the cutoff")
    @context_requires(Ctx.User.user_id, Ctx.User.session_id, "user.review_tab", "user.review_revision")
    async def acceptance_aspect(
        self, params: RemovalConfirmationParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView,
    ) -> dict[str, Any]:
        store = cast(PluginRegistryStorage, connections[REGISTRY])
        presence = cast(PresenceRegistryController, connections[PRESENCE_CONNECTION_KEY])
        inspector = cast(RemovalInspectionController, connections[REMOVAL_INSPECTION])
        request = cast(InspectRemovalScopeParams, state["request"])
        org, operation, keys = request.organization, request.operation_id, request.participants
        account = str(ctx.get(Ctx.User.user_id))
        tab = (str(org), account, str(ctx.get(Ctx.User.session_id)), str(ctx.get("user.review_tab")), int(ctx.get("user.review_revision")))
        inspect = InspectParams(organization=str(org), operation="remove", target=str(request.release),
                                installation_id=params.installation_id)
        recovery = None
        try:
            async with store.removal_session(org, operation, keys) as guarded:
                readers = {REGISTRY: guarded, INTAKE: connections[INTAKE],
                           PLUGIN_TOKENS_CONNECTION_KEY: connections[PLUGIN_TOKENS_CONNECTION_KEY]}
                async with guarded.removal_snapshot():
                    plan = await box.run(InspectPluginChangeAction, inspect, readers)
                    peers = await box.run(CheckReferenceChangeAction, CheckReferenceChangeParams(
                        organization=org, operation="remove", selections=plan.selections, candidate=plan.candidate,
                    ))
                    if tuple(UUID(key) for key in peers.participants) != keys:
                        raise ConflictError("stale_review")
                epochs: tuple[tuple[UUID, int], ...] = ()
                if keys:
                    recovery = request.model_copy(update={"guard_pid": guarded.removal_pid})
                    acquired = await inspector.acquire(recovery)
                    if acquired is None:
                        raise ConflictError("reference_unverified", retryable=True)
                    epochs = acquired
                review = await box.run(ReviewPluginRemovalAction, ReviewPluginRemovalParams(
                    organization=org, organization_name=params.code, installation=params.installation_id,
                    operation_id=operation, guard_pid=guarded.removal_pid, expected_epochs=epochs, plan=plan,
                ), {REMOVAL_INSPECTION: inspector, INTAKE: connections[INTAKE]})
                if review.impact.reasons:
                    raise ConflictError(review.impact.reasons[0])
                async with guarded.removal_transaction(org, operation, keys) as changed:
                    presence.removal_tab(*tab)
                    member = await guarded.active_member(str(org), account)
                    if not member or not member.is_admin:
                        raise OrganizationNotFoundError("not_found")
                    current = await box.run(InspectPluginChangeAction, inspect, readers)
                    if not current.candidate or (current.candidate.name, current.candidate.passport_id) != (
                        params.name, params.passport_id,
                    ):
                        raise ConflictError("stale_review")
                    if (current.selections != plan.selections or current.prepared != plan.prepared
                            or current.proposed.blocked or current.proposed.cycle):
                        raise ConflictError("stale_review")
                    await box.run(BindRemovalReviewAction, BindRemovalReviewParams(
                        organization=str(org), identity=str(state["identity"]), plan=current, removal=review,
                        membership=member.id + "/" + (member.updated_at or member.created_at).isoformat(),
                        confirmation=params.review,
                    ), {PLUGIN_TOKENS_CONNECTION_KEY: connections[PLUGIN_TOKENS_CONNECTION_KEY]})
                    for release in review.scope:
                        await guarded.insert_removal_scope(PluginRemovalScopeCoreEntity(
                            id=uuid4(), organization_id=org, installation=AssociationOne(id=str(params.installation_id)),
                            plugin_version=AssociationOne(id=str(release.release)), wheel_digest=release.wheel_digest,
                            layout_digest=release.layout_digest, created_at=changed, updated_at=None,
                        ))
                    if current.event_effects or params.passport_id == JOURNAL_ID:
                        await box.run(ApplyEventPeriodsAction, ApplyEventPeriodsParams(
                            organization=org, changed_at=changed, selections=current.selections,
                            candidate=current.candidate, remover=(member.id, account),
                        ), {REGISTRY: guarded})
                    await guarded.update("organization_plugin", {"organization_id": str(org), "id": str(params.installation_id)},
                                         {"state": "removing", "reason": None, "updated_at": changed},
                                         changed, account, type(self).__name__)
                    presence.removal_tab(*tab)
        except (TimeoutError, ValueError) as error:
            raise ConflictError("stale_review", retryable=True) from error
        finally:
            if recovery and not await inspector.recover(recovery):
                logging.getLogger(__name__).warning("Reference admission recovery deferred")
        return {"organization": str(org), "committed": current, "changed": changed}

    @summary_aspect("Invalidate grants after commit and notify only the original recipient")
    @emits(PluginRemovalStartedEvent)
    @context_requires(Ctx.User.user_id)
    async def removal_summary(
        self, params: RemovalConfirmationParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView,
    ) -> PluginStateResult:
        cast(PresenceRegistryController, connections[PRESENCE_CONNECTION_KEY]).invalidate(str(state["organization"]))
        intake = cast(EventIntakeController, connections[INTAKE])
        current = cast(InspectResult, state["committed"])
        original = next(row for row in current.selections if row.installation == str(params.installation_id))
        generation = UUID(original.generation) if original.generation else None
        for delivery in current.prepared.requests if current.prepared else ():
            if delivery.subscriber == params.passport_id and delivery.since:
                try:
                    await intake.ended(UUID(str(state["organization"])), params.passport_id, delivery.since, generation)
                except IntakeUnavailableError:
                    logging.getLogger(__name__).warning("The committed removal will be reconciled on intake recovery")
        await box.info(
            Channel.business, "Removal of {%var.passport_id} accepted in {%var.organization_id}",
            PluginRemovalStartedEvent(
                organization_id=str(state["organization"]), installation_id=str(params.installation_id),
                passport_id=params.passport_id, account_id=str(ctx.get(Ctx.User.user_id)),
                occurred_at=cast(datetime, state["changed"]).isoformat(),
            ),
        )
        return PluginStateResult(state="removing")
