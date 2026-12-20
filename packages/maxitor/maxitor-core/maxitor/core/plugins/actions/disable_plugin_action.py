# packages/maxitor/maxitor-core/maxitor/core/plugins/actions/disable_plugin_action.py
"""
DisablePluginAction — an administrator disables a plugin; its sections leave the tree, its data stays (FR-017).

::

    POST /api/v1/plugins/disable  {code, passport_id} {state: "disabled"} | 409 not_enabled | 409 needed_by
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime
from typing import Any, cast
from uuid import UUID

from maxitor.core.errors import ConflictError
from maxitor.core.extensions.event_intake import INTAKE, EventIntakeController, IntakeUnavailableError
from maxitor.core.plugins.actions.administrator import administrator_verdict, registry
from maxitor.core.plugins.actions.admit_requirements import lifecycle
from maxitor.core.plugins.actions.apply_event_periods_action import ApplyEventPeriodsAction, ApplyEventPeriodsParams
from maxitor.core.plugins.actions.change_plugin_state import live_row, move
from maxitor.core.plugins.actions.check_reference_change_action import (
    CheckReferenceChangeAction,
    CheckReferenceChangeParams,
)
from maxitor.core.plugins.actions.inspect_plugin_change_action import InspectParams, InspectPluginChangeAction
from maxitor.core.plugins.actions.request_install_action import ChangeParams, PluginStateResult
from maxitor.core.plugins.events import DisableRefusedEvent, PluginDisabledEvent
from maxitor.core.plugins.plugin_tokens import PLUGIN_TOKENS_CONNECTION_KEY, PluginTokensController
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from maxitor.core.presence.registry import PRESENCE_CONNECTION_KEY, PresenceRegistryController
from maxitor.core.roles import AccountRole
from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID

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
from aoa.action_machine.intents.emits import emits
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.logging import Channel
from aoa.action_machine.model import BaseAction, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


@meta(description="Disable an enabled plugin of the organization", domain=PluginsDomain)
@depends(ApplyEventPeriodsAction, mode=UseCase.extend, description="Publish coverage on the same selection transaction")
@depends(CheckReferenceChangeAction, mode=UseCase.extend, description="Verify protected uses in both directions under the same guard")
@check_roles(AccountRole)
@connection(EventIntakeController, key=INTAKE, description="Resolve the ended delivery period after commit")
@depends(
    InspectPluginChangeAction,
    mode=UseCase.include,
    description="Check the complete proposed selection before publishing it",
)
@connection(PluginTokensController, key=PLUGIN_TOKENS_CONNECTION_KEY, description="Verify the reviewed proposal")
@connection(PluginRegistryStorage, key=REGISTRY, description="The schema plugins")
@connection(PresenceRegistryController, key=PRESENCE_CONNECTION_KEY, description="Invalidate the old membership grants")
class DisablePluginAction(BaseAction[ChangeParams, PluginStateResult]):
    """
    AI-CORE-BEGIN
    ROLE: Take a plugin out of the organization's tree without touching its data.
    CONTRACT: 404 for a plugin the organization does not run; 409 not_enabled in another state, 409 needed_by naming every enabled plugin that needs it.
    AI-CORE-END
    """

    @access_decide("Let through only an active administrator of the organization")
    @context_requires(Ctx.User.user_id)
    async def administrator_access_decide(self, params: ChangeParams, box: ToolsBox, connections: Connections, ctx: ContextView) -> Verdict:
        """The same refusal as for a made-up address."""
        _ = box
        return await administrator_verdict(connections, params.code, str(ctx.get(Ctx.User.user_id)))

    @cast(Callable[[Any], Any], result_instance("organization_id", str))
    @cast(Callable[[Any], Any], result_instance("ended", tuple, required=False))
    @regular_aspect("Refuse while an enabled plugin needs it, then move it to disabled")
    @context_requires(Ctx.User.user_id)
    @emits(DisableRefusedEvent)
    async def disable_aspect(self, params: ChangeParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView) -> dict[str, Any]:
        """Every enabled plugin that needs it is named in the refusal."""
        _ = state
        account_id = str(ctx.get(Ctx.User.user_id))
        intake = cast(EventIntakeController, connections[INTAKE])
        ended = None
        async with lifecycle(connections, params.code, account_id) as (organization, changed):
            row = await live_row(connections, organization["id"], params.passport_id, "enabled")
            review = await box.run(
                InspectPluginChangeAction,
                InspectParams(
                    organization=organization["id"],
                    target=row["version_id"],
                    operation="disable",
                    confirmation=params.review,
                ),
                {
                    REGISTRY: registry(connections),
                    INTAKE: connections[INTAKE], PLUGIN_TOKENS_CONNECTION_KEY: connections[PLUGIN_TOKENS_CONNECTION_KEY],
                },
            )
            dependents = (
                await registry(connections).enabled_dependents(organization["id"], params.passport_id)
                if review.proposed.blocked
                else []
            )
            if dependents:
                names = [d["passport_id"] for d in dependents]
                await box.warning(
                    Channel.business,
                    "Disabling {%var.passport_id} refused in {%var.organization_id}: needed by {%var.dependents}",
                    DisableRefusedEvent(
                        organization_id=organization["id"],
                        passport_id=params.passport_id,
                        account_id=account_id,
                        dependents=names,
                    ),
                )
                raise ConflictError(
                    "needed_by", dependents=[{"passport_id": d["passport_id"], "title": d["title"]} for d in dependents]
                )
            if review.proposed.blocked or review.proposed.cycle:
                raise ConflictError("stale_review")
            if review.candidate and any(s.references.version for s in (review.candidate, *review.selections)):
                protection = await box.run(CheckReferenceChangeAction, CheckReferenceChangeParams(
                    organization=UUID(organization["id"]), operation="disable",
                    selections=review.selections, candidate=review.candidate,
                ))
                if not protection.allowed:
                    raise ConflictError(protection.reason)
            if intake.delivery_active:
                org = UUID(organization["id"])
                for item in await registry(connections).event_installations(org, params.passport_id):
                    if str(item.id) == row["row_id"]:
                        grant = item.grant.entity if item.grant else None
                        ended = (org, params.passport_id, item.since, grant.generation if grant else None)
            if params.passport_id == JOURNAL_ID:
                grant_to_end = await registry(connections).last_journal_grant(organization["id"])
                if grant_to_end and not grant_to_end.ended_at:
                    await registry(connections).end_journal_grant(
                        grant_to_end, organization["user_id"], account_id, changed
                    )
            await move(
                connections, organization["id"], row["row_id"], "disabled", account_id, type(self).__name__, changed
            )
            if review.event_effects:
                await box.run(ApplyEventPeriodsAction, ApplyEventPeriodsParams(
                    organization=UUID(organization["id"]), changed_at=changed,
                    selections=review.selections, candidate=review.candidate,
                ), {REGISTRY: registry(connections)})
        return {"organization_id": organization["id"], "ended": ended}

    @summary_aspect("Invalidate the previous grants and reconcile delivery only after the change has committed")
    @context_requires(Ctx.User.user_id)
    @emits(PluginDisabledEvent)
    async def disable_summary(self, params: ChangeParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView) -> PluginStateResult:
        organization_id = cast(str, state["organization_id"])
        ended = cast(tuple[UUID, str, datetime, UUID | None] | None, state["ended"])
        intake = cast(EventIntakeController, connections[INTAKE])
        cast(PresenceRegistryController, connections[PRESENCE_CONNECTION_KEY]).invalidate(organization_id)
        if ended and (ended[1] == JOURNAL_ID or not await registry(connections).unsettled_event_losses(ended[0], ended[1])):
            try:
                await intake.ended(*ended)
            except IntakeUnavailableError:
                logging.getLogger(__name__).warning("Delivery period will be reconciled before dispatch")
        await box.info(
            Channel.business,
            "{%var.passport_id} disabled in {%var.organization_id}",
            PluginDisabledEvent(
                organization_id=organization_id, passport_id=params.passport_id, account_id=str(ctx.get(Ctx.User.user_id))
            ),
        )
        return PluginStateResult(state="disabled")
