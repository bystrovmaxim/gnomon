"""Withdraw the live authorization first. A rolled back decision has no external effects."""

import logging
from datetime import datetime
from typing import Any, cast
from uuid import UUID

from maxitor.core.errors import ConflictError
from maxitor.core.extensions.event_intake import INTAKE, EventIntakeController, IntakeUnavailableError
from maxitor.core.plugins.actions.administrator import administrator_verdict, registry
from maxitor.core.plugins.actions.admit_requirements import lifecycle
from maxitor.core.plugins.actions.apply_event_periods_action import ApplyEventPeriodsAction, ApplyEventPeriodsParams
from maxitor.core.plugins.actions.check_pending_events_action import CheckPendingEventsAction, CheckPendingEventsParams
from maxitor.core.plugins.actions.review_plugin_change_action import ReviewChangeParams, ReviewPluginChangeAction
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from maxitor.core.presence.registry import PRESENCE_CONNECTION_KEY, PresenceRegistryController
from maxitor.core.roles import AccountRole
from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID
from pydantic import Field

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.context.ctx_constants import Ctx
from aoa.action_machine.intents.access_control import Verdict
from aoa.action_machine.intents.access_decide import access_decide
from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class RevokeParams(BaseParams):
    code: str = Field(min_length=1, max_length=200, description="Addressed organization")
    installation: UUID = Field(description="Displayed installation")
    digest: str = Field(pattern="^[0-9a-f]{64}$", description="Reviewed wheel digest")
    generation: UUID = Field(description="Displayed grant")


class RevokeResult(BaseResult):
    revoked: bool = Field(description="Access ended at commit")


@meta(description="End the selected approval and invalidate the organization's open tabs", domain=PluginsDomain)
@depends(ApplyEventPeriodsAction, mode=UseCase.extend, description="Publish coverage on the same selection transaction")
@check_roles(AccountRole)
@depends(CheckPendingEventsAction, mode=UseCase.extend, description="Inspect any affected optional subscribers")
@depends(
    ReviewPluginChangeAction,
    mode=UseCase.include,
    description="Check the complete proposed selection before publishing it",
)
@connection(PluginRegistryStorage, key=REGISTRY, description="Current organization and verified releases")
@connection(EventIntakeController, key=INTAKE, description="Selected events extension")
@connection(PresenceRegistryController, key=PRESENCE_CONNECTION_KEY, description="Current organization tabs")
class RevokeJournalAction(BaseAction[RevokeParams, RevokeResult]):
    @access_decide("Require an administrator of the addressed organization")
    @context_requires(Ctx.User.user_id)
    async def administrator_access_decide(
        self, params: RevokeParams, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> Verdict:
        _ = box
        return await administrator_verdict(connections, params.code, str(ctx.get(Ctx.User.user_id)))

    @result_instance("organization", str, required=True)  # type: ignore[untyped-decorator]
    @result_instance("since", list, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Close only the reviewed authorization under the lifecycle guard")
    @context_requires(Ctx.User.user_id)
    async def close_aspect(
        self, params: RevokeParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> dict[str, Any]:
        _ = state, box
        actor = str(ctx.get(Ctx.User.user_id))
        store = registry(connections)
        async with lifecycle(connections, params.code, actor) as (org, when):
            grant = await store.last_journal_grant(org["id"])
            row = await store.plugin_for(org["id"], JOURNAL_ID)
            if (
                not grant
                or grant.ended_at is not None
                or grant.generation != params.generation
                or str(grant.organization_plugin.id) != str(params.installation)
                or grant.wheel_digest != params.digest
            ):
                raise ConflictError("stale_grant")
            if (
                not row
                or row["row_id"] != str(params.installation)
                or row["sha256"] != params.digest
                or row["version_id"] != str(grant.plugin_version.id)
            ):
                raise ConflictError("stale_grant")
            review = await box.run(
                ReviewPluginChangeAction,
                ReviewChangeParams(
                    organization=org["id"], version=row["version_id"], installation=row["row_id"], mode="revoke"
                ),
                {REGISTRY: store},
            )
            if review.event_effects:
                checked = await box.run(CheckPendingEventsAction, CheckPendingEventsParams(
                    organization=UUID(org["id"]), selections=review.selections, candidate=review.candidate,
                    operation="revoke",
                ), {REGISTRY: store, INTAKE: connections[INTAKE]})
                if checked.unavailable or checked.pending_events:
                    raise ConflictError("events_unavailable" if checked.unavailable else "pending_events")
            since = [
                r.since
                for r in await store.event_installations(UUID(org["id"]), JOURNAL_ID, recipient=JOURNAL_ID)
                if str(r.id) == row["row_id"]
            ]
            await store.end_journal_grant(grant, org["user_id"], actor, when)
            if review.event_effects:
                await box.run(ApplyEventPeriodsAction, ApplyEventPeriodsParams(
                    organization=UUID(org["id"]), changed_at=when,
                    selections=review.selections, candidate=review.candidate,
                ), {REGISTRY: store})
        return {"organization": org["id"], "since": since}

    @summary_aspect("Invalidate open tabs after commit and retire the closed generation")
    async def notify_summary(
        self, params: RevokeParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> RevokeResult:
        _ = box
        org = cast(str, state["organization"])
        cast(PresenceRegistryController, connections[PRESENCE_CONNECTION_KEY]).invalidate(org)
        intake = cast(EventIntakeController, connections[INTAKE])
        for since in cast(list[datetime], state["since"]):
            try:
                await intake.ended(UUID(org), JOURNAL_ID, since, params.generation)
            except IntakeUnavailableError:
                logging.getLogger(__name__).warning("Closed grant will be reconciled before dispatch")
        return RevokeResult(revoked=True)
