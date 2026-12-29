# packages/maxitor/maxitor-core/maxitor/core/plugins/actions/enable_plugin_action.py
"""
EnablePluginAction — an administrator enables a disabled plugin; its sections come back with all their data.

::

    POST /api/v1/plugins/enable  {code, passport_id} {state: "enabled"} | 409 not_disabled | 409 dependency_disabled
"""

from __future__ import annotations

from typing import cast
from uuid import UUID

from maxitor.core.errors import ConflictError
from maxitor.core.extensions.event_intake import INTAKE, EventIntakeController
from maxitor.core.plugins.actions.administrator import administrator_verdict, registry
from maxitor.core.plugins.actions.admit_requirements import admit, lifecycle
from maxitor.core.plugins.actions.apply_event_periods_action import ApplyEventPeriodsAction, ApplyEventPeriodsParams
from maxitor.core.plugins.actions.change_plugin_state import live_row, move
from maxitor.core.plugins.actions.check_event_inventory_action import CheckEventInventoryAction, EventInventoryParams
from maxitor.core.plugins.actions.check_reference_change_action import (
    CheckReferenceChangeAction,
    CheckReferenceChangeParams,
)
from maxitor.core.plugins.actions.inspect_plugin_change_action import InspectParams, InspectPluginChangeAction
from maxitor.core.plugins.actions.request_install_action import ChangeParams, PluginStateResult
from maxitor.core.plugins.events import PluginEnabledEvent
from maxitor.core.plugins.plugin_tokens import PLUGIN_TOKENS_CONNECTION_KEY, PluginTokensController
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from maxitor.core.plugins.tree_builder import TreeRefusedError
from maxitor.core.presence.registry import PRESENCE_CONNECTION_KEY, PresenceRegistryController
from maxitor.core.roles import AccountRole

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.context.ctx_constants import Ctx
from aoa.action_machine.intents.access_control import Verdict
from aoa.action_machine.intents.access_decide import access_decide
from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.emits import emits
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.logging import Channel
from aoa.action_machine.model import BaseAction, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


@meta(description="Enable a disabled plugin of the organization", domain=PluginsDomain)
@depends(ApplyEventPeriodsAction, mode=UseCase.extend, description="Publish coverage on the same selection transaction")
@depends(CheckReferenceChangeAction, mode=UseCase.extend, description="Verify protected uses in both directions under the same guard")
@check_roles(AccountRole)
@connection(EventIntakeController, key=INTAKE, description="Optional event change inspection")
@depends(CheckEventInventoryAction, mode=UseCase.extend, description="Check the reviewed event declarations")
@depends(
    InspectPluginChangeAction,
    mode=UseCase.include,
    description="Check the complete proposed selection before publishing it",
)
@connection(PluginTokensController, key=PLUGIN_TOKENS_CONNECTION_KEY, description="Verify the reviewed proposal")
@connection(PresenceRegistryController, key=PRESENCE_CONNECTION_KEY, description="Refresh optional connections in open tabs")
@connection(PluginRegistryStorage, key=REGISTRY, description="The schema plugins")
class EnablePluginAction(BaseAction[ChangeParams, PluginStateResult]):
    """
    AI-CORE-BEGIN
    ROLE: Bring a disabled plugin back into the organization's tree.
    CONTRACT: 404 for a plugin the organization does not run; 409 not_disabled in another state, 409 dependency_disabled while a plugin it needs is disabled.
    AI-CORE-END
    """

    @access_decide("Let through only an active administrator of the organization")
    @context_requires(Ctx.User.user_id)
    async def administrator_access_decide(self, params: ChangeParams, box: ToolsBox, connections: Connections, ctx: ContextView) -> Verdict:
        """The same refusal as for a made-up address."""
        _ = box
        return await administrator_verdict(connections, params.code, str(ctx.get(Ctx.User.user_id)))

    @summary_aspect("Refuse while a plugin it needs is disabled, then move it to enabled")
    @context_requires(Ctx.User.user_id)
    @emits(PluginEnabledEvent)
    async def enable_summary(self, params: ChangeParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView) -> PluginStateResult:
        """Its dependencies must be enabled: a plugin never runs without what it needs."""
        _ = state
        account_id = str(ctx.get(Ctx.User.user_id))
        async with lifecycle(connections, params.code, account_id) as (organization, changed):
            row = await live_row(connections, organization["id"], params.passport_id, "disabled")
            if await admit(registry(connections), row):
                await box.run(
                    CheckEventInventoryAction,
                    EventInventoryParams(activation=True, version_id=row["version_id"], digest=row.get("sha256", "")),
                    {REGISTRY: registry(connections)},
                )
            try:
                review = await box.run(
                    InspectPluginChangeAction,
                    InspectParams(
                        organization=organization["id"],
                        target=row["version_id"],
                        operation="enable",
                        confirmation=params.review,
                    ),
                    {
                        REGISTRY: registry(connections),
                        INTAKE: connections[INTAKE], PLUGIN_TOKENS_CONNECTION_KEY: connections[PLUGIN_TOKENS_CONNECTION_KEY],
                    },
                )
            except TreeRefusedError as error:
                raise ConflictError("navigation", detail=error.reason) from None
            if not any(
                selection.installation == row["row_id"] and selection.version_id == row["version_id"]
                and selection.state == "disabled" for selection in review.selections
            ):
                raise ConflictError("stale_review")
            if review.proposed.blocked:
                raise ConflictError("dependency_disabled", dependencies=list(review.proposed.blocked))
            if review.proposed.cycle:
                raise ConflictError("dependency_cycle", chain=list(review.proposed.cycle))
            if review.candidate and (
                review.candidate.references.version or any(s.references.version for s in review.selections)
            ):
                protection = await box.run(CheckReferenceChangeAction, CheckReferenceChangeParams(
                    organization=UUID(organization["id"]), operation="enable",
                    selections=review.selections, candidate=review.candidate,
                ))
                if not protection.allowed:
                    raise ConflictError(protection.reason)
            await move(
                connections, organization["id"], row["row_id"], "enabled", account_id, type(self).__name__, changed
            )
            if review.event_effects:
                await box.run(ApplyEventPeriodsAction, ApplyEventPeriodsParams(
                    organization=UUID(organization["id"]), changed_at=changed,
                    selections=review.selections, candidate=review.candidate,
                ), {REGISTRY: registry(connections)})
        if review.effects:
            cast(PresenceRegistryController, connections[PRESENCE_CONNECTION_KEY]).invalidate(organization["id"])
        await box.info(
            Channel.business,
            "{%var.passport_id} enabled in {%var.organization_id}",
            PluginEnabledEvent(
                organization_id=organization["id"], passport_id=params.passport_id, account_id=account_id
            ),
        )
        return PluginStateResult(state="enabled")
