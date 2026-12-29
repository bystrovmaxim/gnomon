"""Read-only preview on the same writable organization tab as the eventual command."""

from collections.abc import Callable
from operator import not_
from typing import Any, Literal, cast
from uuid import UUID

from maxitor.core.errors import ConflictError, OrganizationNotFoundError
from maxitor.core.extensions.event_intake import INTAKE, EventIntakeController
from maxitor.core.plugins.actions.administrator import administered, administrator_verdict, fits_core, registry
from maxitor.core.plugins.actions.admit_requirements import admit
from maxitor.core.plugins.actions.bind_removal_review_action import BindRemovalReviewAction, BindRemovalReviewParams
from maxitor.core.plugins.actions.check_event_inventory_action import CheckEventInventoryAction, EventInventoryParams
from maxitor.core.plugins.actions.check_reference_change_action import (
    CheckReferenceChangeAction,
    CheckReferenceChangeParams,
)
from maxitor.core.plugins.actions.inspect_plugin_change_action import (
    ChangeEffectSchema,
    InspectionOperation,
    InspectParams,
    InspectPluginChangeAction,
    InspectResult,
)
from maxitor.core.plugins.actions.request_install_action import PluginParams
from maxitor.core.plugins.actions.review_plugin_removal_action import (
    RemovalImpactSchema,
    ReviewPluginRemovalAction,
    ReviewPluginRemovalParams,
    ReviewPluginRemovalResult,
)
from maxitor.core.plugins.event_effect_schema import EventEffectSchema
from maxitor.core.plugins.plugin_tokens import PLUGIN_TOKENS_CONNECTION_KEY, PluginTokensController
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.reference_use_decision import ReferenceUseDecision
from maxitor.core.plugins.removal_inspection_controller import REMOVAL_INSPECTION, RemovalInspectionController
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from maxitor.core.plugins.tree_builder import TreeRefusedError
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
from aoa.action_machine.model import BaseAction, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class PreviewParams(PluginParams):
    installation_id: UUID | None = Field(default=None, description="Exact installation required for a removal preview")
    operation: Literal["install", "retry", "enable", "disable", "revoke", "remove"] = Field(
        description="Requested lifecycle change"
    )


class PreviewResult(BaseResult):
    removal: RemovalImpactSchema | None = Field(default=None, exclude_if=not_, description="Removal-only consequences")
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
@connection(PresenceRegistryController, key=PRESENCE_CONNECTION_KEY, description="Current writable review tab")
@connection(RemovalInspectionController, key=REMOVAL_INSPECTION, description="Private storage inspection")
@depends(BindRemovalReviewAction, mode=UseCase.extend, description="Seal a verified removal for this writable tab")
@depends(ReviewPluginRemovalAction, mode=UseCase.extend, description="Review a removal outside the registry transaction")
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

    @result_instance("adding", bool, required=True)  # type: ignore[untyped-decorator]
    @result_instance("approval", bool, required=True)  # type: ignore[untyped-decorator]
    @result_instance("operation", str, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Classify the change and require an exact installation only for a removal review")
    async def operation_aspect(
        self, params: PreviewParams, state: BaseState, box: ToolsBox, connections: Connections,
    ) -> dict[str, Any]:
        if (params.operation == "remove") != (params.installation_id is not None):
            raise ConflictError("stale_review")
        if params.operation == "revoke" and params.passport_id != JOURNAL_ID:
            raise ConflictError("stale_review")
        adding = params.operation in ("install", "retry", "enable")
        approval = adding and params.passport_id == JOURNAL_ID
        return {"adding": adding, "approval": approval, "operation": "grant" if approval else params.operation}

    @result_instance("release", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("plan", InspectResult, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Check the candidate and resolve both sides inside one guarded snapshot")
    @context_requires(Ctx.User.user_id, Ctx.User.session_id, "user.review_tab", "user.review_revision")
    async def guarded_aspect(self, params: PreviewParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView) -> dict[str, Any]:
        adding, approval = bool(state["adding"]), bool(state["approval"])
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
            identity = membership = ""
            if params.operation == "remove":
                if row["row_id"] != str(params.installation_id):
                    raise ConflictError("stale_review")
                if row["row_state"] not in ("enabled", "disabled"):
                    raise ConflictError("not_removable")
                account = str(ctx.get(Ctx.User.user_id))
                member = await store.active_member(org, account)
                if not member or not member.is_admin:
                    raise OrganizationNotFoundError("not_found")
                membership = member.id + "/" + (member.updated_at or member.created_at).isoformat()
                presence = cast(PresenceRegistryController, connections[PRESENCE_CONNECTION_KEY])
                identity = presence.begin_removal_review(
                    org, account, str(ctx.get(Ctx.User.session_id)), str(ctx.get("user.review_tab")),
                    int(ctx.get("user.review_revision")), row["row_id"],
                )
            elif row["row_state"] != expected[params.operation]:
                raise ConflictError("stale_review")
            refusal = None
            if adding and (row["version_state"] != "active" or (
                params.operation == "install" and row["plugin_state"] != "listed"
            )):
                refusal = "not_installable"
            elif adding and not fits_core(row["core_range"]):
                refusal = "core_range"
            elif adding:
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
                        organization=org, target=row["version_id"], operation=cast(InspectionOperation, state["operation"]),
                        installation_id=params.installation_id,
                    ),
                    {REGISTRY: store, INTAKE: connections[INTAKE], PLUGIN_TOKENS_CONNECTION_KEY: connections[PLUGIN_TOKENS_CONNECTION_KEY]},
                )
            except TreeRefusedError as error:
                raise ConflictError("navigation", detail=error.reason) from None
        return {
            "release": {
                "organization": org,
                "organization_name": user["name"],
                "membership": membership,
                "review_identity": identity,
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

    @result_instance("release", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("plan", InspectResult, required=True)  # type: ignore[untyped-decorator]
    @result_instance("removal", ReviewPluginRemovalResult, required=False)  # type: ignore[untyped-decorator]
    @regular_aspect("Collect private storage, reference and delivery evidence without holding the registry transaction")
    async def removal_aspect(
        self, params: PreviewParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        row = cast(dict[str, Any], state["release"])
        plan = cast(InspectResult, state["plan"])
        removal = None
        if params.operation == "remove" and params.installation_id:
            removal = await box.run(
                ReviewPluginRemovalAction,
                ReviewPluginRemovalParams(
                    organization=UUID(row["organization"]), organization_name=row["organization_name"],
                    installation=params.installation_id, plan=plan,
                ),
                {REMOVAL_INSPECTION: connections[REMOVAL_INSPECTION], INTAKE: connections[INTAKE]},
            )
        return {"release": row, "plan": plan, "removal": removal}

    @result_instance("release", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("plan", InspectResult, required=True)  # type: ignore[untyped-decorator]
    @result_instance("removal", ReviewPluginRemovalResult, required=False)  # type: ignore[untyped-decorator]
    @regular_aspect("Recheck the original membership and installation after all external reads")
    @context_requires(Ctx.User.user_id)
    async def freshness_aspect(
        self, params: PreviewParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> dict[str, Any]:
        row = cast(dict[str, Any], state["release"])
        plan = cast(InspectResult, state["plan"])
        if params.operation == "remove":
            store = cast(PluginRegistryStorage, connections[REGISTRY])
            async with store.read_period(params.code) as org:
                member = await store.active_member(org, str(ctx.get(Ctx.User.user_id)))
                if org != row["organization"] or not member or not member.is_admin:
                    raise OrganizationNotFoundError("not_found")
                if member.id + "/" + (member.updated_at or member.created_at).isoformat() != row["membership"]:
                    raise ConflictError("stale_review")
                now = await store.selections(org)
                if any(r.organization_id != org or not r.is_field_loaded("created_at") for r in now):
                    raise ConflictError("stale_review")
                if {(r.id, r.plugin_version_id, r.state.current_state, r.updated_at or r.created_at) for r in now} != {
                    (s.installation, s.version_id, s.state, s.period) for s in plan.selections
                }:
                    raise ConflictError("stale_review")
        return {"release": row, "plan": plan, "removal": state["removal"]}

    @result_instance("release", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("plan", InspectResult, required=True)  # type: ignore[untyped-decorator]
    @result_instance("removal", ReviewPluginRemovalResult, required=False)  # type: ignore[untyped-decorator]
    @result_instance("proof", str, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Seal one tab's current effects and withhold authorization if any decision is incomplete")
    @context_requires(Ctx.User.user_id, Ctx.User.session_id, "user.review_tab", "user.review_revision")
    async def proof_aspect(
        self, params: PreviewParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> dict[str, Any]:
        row = cast(dict[str, Any], state["release"])
        plan = cast(InspectResult, state["plan"])
        removal = cast(ReviewPluginRemovalResult | None, state["removal"])
        proof = plan.review
        if removal:
            info = removal.impact
            identity = row["review_identity"]
            account, session = str(ctx.get(Ctx.User.user_id)), str(ctx.get(Ctx.User.session_id))
            tab, revision = str(ctx.get("user.review_tab")), int(ctx.get("user.review_revision"))
            proof = ""
            if not info.reasons and plan.prepared:
                binding = await box.run(
                    BindRemovalReviewAction,
                    BindRemovalReviewParams(
                        identity=identity, membership=row["membership"], organization=row["organization"],
                        plan=plan, removal=removal,
                    ),
                    {PLUGIN_TOKENS_CONNECTION_KEY: connections[PLUGIN_TOKENS_CONNECTION_KEY]},
                )
                proof = binding.proof
            presence = cast(PresenceRegistryController, connections[PRESENCE_CONNECTION_KEY])
            presence.finish_removal_review(
                row["organization"], account, session, tab, revision, str(info.installation_id), identity, proof,
            )
        return {"release": row, "plan": plan, "removal": removal, "proof": proof}

    @summary_aspect("Return the public release facts and withhold ordinary confirmation for a separate consent")
    async def preview_summary(self, params: PreviewParams, state: BaseState, box: ToolsBox, connections: Connections) -> PreviewResult:
        _ = box, connections
        row = cast(dict[str, Any], state["release"])
        approval, refusal = row["approval"], row["refusal"]
        plan = cast(InspectResult, state["plan"])
        removal = cast(ReviewPluginRemovalResult | None, state["removal"])
        if removal and removal.impact.reasons:
            refusal = removal.impact.reasons[0]
        if not refusal:
            if plan.unavailable:
                refusal = "events_unavailable"
            elif plan.pending_events:
                refusal = "pending_events"
        return PreviewResult(
            removal=removal.impact if removal else None,
            event_effects=removal.event_effects if removal else plan.event_effects,
            current_reference_uses=plan.current_reference_uses,
            reference_uses=plan.reference_uses,
            pending_events=removal.pending_events if removal else plan.pending_events,
            version_id=row["version_id"],
            version=row["version"],
            digest=row["sha256"],
            blocked=plan.proposed.blocked,
            cycle=plan.proposed.cycle,
            refusal=refusal,
            approval=approval,
            effects=plan.effects,
            review="" if approval or refusal or params.operation == "revoke" else str(state["proof"]),
        )
