"""Read-only preview on the same writable organization tab as the eventual command."""

from collections.abc import Callable
from typing import Any, Literal, cast
from uuid import UUID

from maxitor.core.errors import ConflictError, OrganizationNotFoundError
from maxitor.core.extensions.event_intake import INTAKE, EventIntakeController
from maxitor.core.plugins.actions.administrator import administered, administrator_verdict, fits_core, registry
from maxitor.core.plugins.actions.admit_requirements import admit
from maxitor.core.plugins.actions.check_event_inventory_action import CheckEventInventoryAction, EventInventoryParams
from maxitor.core.plugins.actions.check_reference_change_action import (
    CheckReferenceChangeAction,
    CheckReferenceChangeParams,
)
from maxitor.core.plugins.actions.inspect_plugin_change_action import (
    ChangeEffectSchema,
    InspectParams,
    InspectPluginChangeAction,
    InspectResult,
)
from maxitor.core.plugins.actions.request_install_action import PluginParams
from maxitor.core.plugins.event_effect_schema import EventEffectSchema
from maxitor.core.plugins.plugin_tokens import PLUGIN_TOKENS_CONNECTION_KEY, PluginTokensController
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.reference_use_decision import ReferenceUseDecision
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from maxitor.core.plugins.tree_builder import TreeRefusedError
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
from aoa.action_machine.model import BaseAction, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class PreviewParams(PluginParams):
    operation: Literal["install", "retry", "enable", "disable", "revoke"] = Field(
        description="Requested lifecycle change"
    )


class PreviewResult(BaseResult):
    current_reference_uses: tuple[ReferenceUseDecision, ...] = Field(default=(), description="Existing uses before this change")
    reference_uses: tuple[ReferenceUseDecision, ...] = Field(default=(), description="Proposed protected uses on direct connections")
    version_id: str = Field(description="Reviewed release")
    version: str = Field(description="Release version")
    digest: str = Field(description="Exact package digest")
    blocked: tuple[str, ...] = Field(description="Required plugin blockers")
    cycle: tuple[str, ...] = Field(description="Closed active cycle")
    refusal: str | None = Field(description="Core, inventory or package blocker")
    approval: bool = Field(description="Separate release-specific consent required")
    effects: tuple[ChangeEffectSchema, ...] = Field(description="Current and proposed optional connections")
    event_effects: tuple[EventEffectSchema, ...] = Field(default=(), description="Subscription changes grouped by source")
    pending_events: int = Field(default=0, description="Unresolved positions that would lose coverage")
    review: str = Field(description="Confirmation binding for a regular command", repr=False)


@meta(description="Preview a marketplace command and its effects without changing a selection", domain=PluginsDomain)
@check_roles(AccountRole)
@connection(EventIntakeController, key=INTAKE, description="Optional event change inspection")
@connection(PluginRegistryStorage, key=REGISTRY, description="One organization snapshot")
@connection(PluginTokensController, key=PLUGIN_TOKENS_CONNECTION_KEY, description="Seal the proposal")
@depends(CheckEventInventoryAction, mode=UseCase.extend, description="Check the reviewed event declarations")
@depends(CheckReferenceChangeAction, mode=UseCase.extend, description="Check reference continuity before confirming a change")
@depends(InspectPluginChangeAction, mode=UseCase.include, description="Resolve both sides of every affected connection")
class PreviewPluginChangeAction(BaseAction[PreviewParams, PreviewResult]):
    @access_decide("Require an active administrator")
    @context_requires(Ctx.User.user_id)
    async def administrator_access_decide(self, params: PreviewParams, box: ToolsBox, connections: Connections, ctx: ContextView) -> Verdict:
        _ = box
        return await administrator_verdict(connections, params.code, str(ctx.get(Ctx.User.user_id)))

    @result_instance("release", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("plan", InspectResult, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Check the candidate and resolve both sides inside one guarded snapshot")
    @context_requires(Ctx.User.user_id)
    async def guarded_aspect(self, params: PreviewParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView) -> dict[str, Any]:
        _ = state
        store = registry(connections)
        async with store.read_period(params.code) as org:
            user = await administered(connections, params.code, str(ctx.get(Ctx.User.user_id)))
            row = await store.plugin_for(org, params.passport_id)
            if user["id"] != org or not row:
                raise OrganizationNotFoundError("not_found")
            expected = {
                "install": None,
                "retry": "failed",
                "enable": "disabled",
                "disable": "enabled",
                "revoke": "enabled",
            }
            if row["row_state"] != expected[params.operation] or (
                params.operation == "revoke" and params.passport_id != JOURNAL_ID
            ):
                raise ConflictError("stale_review")
            adding = params.operation in ("install", "retry", "enable")
            approval = adding and params.passport_id == JOURNAL_ID
            refusal = None
            if adding:
                if row["version_state"] != "active" or (
                    params.operation == "install" and row["plugin_state"] != "listed"
                ):
                    refusal = "not_installable"
                elif not fits_core(row["core_range"]):
                    refusal = "core_range"
                else:
                    try:
                        if await admit(store, row, journal_transition=approval):
                            await box.run(
                                CheckEventInventoryAction,
                                EventInventoryParams(activation=True, version_id=row["version_id"], digest=row.get("sha256", "")),
                                {REGISTRY: store},
                            )
                    except ConflictError as error:
                        refusal = error.reason
            try:
                plan = await box.run(
                    InspectPluginChangeAction,
                    InspectParams(
                        organization=org, target=row["version_id"], operation="grant" if approval else params.operation
                    ),
                    {REGISTRY: store, INTAKE: connections[INTAKE], PLUGIN_TOKENS_CONNECTION_KEY: connections[PLUGIN_TOKENS_CONNECTION_KEY]},
                )
            except TreeRefusedError as error:
                raise ConflictError("navigation", detail=error.reason) from None
        return {
            "release": {
                "organization": org,
                "version_id": row["version_id"],
                "version": row["version"],
                "sha256": row["sha256"],
                "refusal": refusal,
                "approval": approval,
            },
            "plan": plan,
        }

    @cast(Callable[[Any], Any], result_instance("release", dict, required=True))
    @cast(Callable[[Any], Any], result_instance("plan", InspectResult, required=True))
    @regular_aspect("Check reference continuity against the captured selections without further registry reads")
    async def continuity_aspect(self, params: PreviewParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        _ = connections
        release = cast(dict[str, Any], state["release"])
        plan = cast(InspectResult, state["plan"])
        eligible = not any((release["refusal"], release["approval"], plan.proposed.blocked, plan.proposed.cycle))
        if eligible and params.operation in ("enable", "disable") and plan.candidate and (
            plan.candidate.references.version or any(s.references.version for s in plan.selections)
        ):
            protection = await box.run(CheckReferenceChangeAction, CheckReferenceChangeParams(
                organization=UUID(release["organization"]), operation=params.operation, selections=plan.selections,
                candidate=plan.candidate,
            ))
            if not protection.allowed:
                release = {**release, "refusal": protection.reason}
        return {"release": release, "plan": plan}

    @summary_aspect("Return the public release facts and withhold ordinary confirmation for a separate consent")
    async def preview_summary(self, params: PreviewParams, state: BaseState, box: ToolsBox, connections: Connections) -> PreviewResult:
        _ = box, connections
        row = cast(dict[str, Any], state["release"])
        approval, refusal = row["approval"], row["refusal"]
        plan = cast(InspectResult, state["plan"])
        if not refusal:
            if plan.unavailable:
                refusal = "events_unavailable"
            elif plan.pending_events:
                refusal = "pending_events"
        return PreviewResult(
            event_effects=plan.event_effects,
            current_reference_uses=plan.current_reference_uses,
            reference_uses=plan.reference_uses,
            pending_events=plan.pending_events,
            version_id=row["version_id"],
            version=row["version"],
            digest=row["sha256"],
            blocked=plan.proposed.blocked,
            cycle=plan.proposed.cycle,
            refusal=refusal,
            approval=approval,
            effects=plan.effects,
            review="" if approval or refusal or params.operation == "revoke" else plan.review,
        )
