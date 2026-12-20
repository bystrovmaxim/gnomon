"""Explicit organization consent for the reviewed Event Log installation."""

import hmac
from typing import Any, Literal, cast
from uuid import UUID, uuid4

from maxitor.core.datamodel.plugins.organization_journal_grant import OrganizationJournalGrantCoreEntity
from maxitor.core.errors import ConflictError
from maxitor.core.extensions.event_intake import INTAKE, EventIntakeController
from maxitor.core.plugins.actions.administrator import administrator_verdict, fits_core, registry
from maxitor.core.plugins.actions.admit_requirements import admit, display_requirements, lifecycle
from maxitor.core.plugins.actions.apply_event_periods_action import ApplyEventPeriodsAction, ApplyEventPeriodsParams
from maxitor.core.plugins.actions.change_plugin_state import move
from maxitor.core.plugins.actions.check_event_inventory_action import CheckEventInventoryAction, EventInventoryParams
from maxitor.core.plugins.actions.inspect_plugin_change_action import InspectParams, InspectPluginChangeAction
from maxitor.core.plugins.event_preview import event_preview
from maxitor.core.plugins.plugin_tokens import PLUGIN_TOKENS_CONNECTION_KEY, PluginTokensController
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from maxitor.core.plugins.tree_builder import TreeRefusedError
from maxitor.core.presence.registry import PRESENCE_CONNECTION_KEY, PresenceRegistryController
from maxitor.core.roles import AccountRole
from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID
from pydantic import Field, field_validator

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
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class GrantParams(BaseParams):
    code: str = Field(min_length=1, max_length=200, description="Addressed organization")
    installation: UUID = Field(description="Displayed installation")
    version_id: UUID = Field(description="Reviewed version")
    digest: str = Field(pattern="^[0-9a-f]{64}$", description="Reviewed wheel digest")
    review: str = Field(pattern="^[0-9a-f]{64}$", description="Proof for this exact preview", repr=False)
    confirmed: Literal[True] = Field(description="Explicit administrator confirmation")

    @field_validator("confirmed", mode="before")
    @classmethod
    def explicit(cls, value: object) -> bool:
        if value is not True:
            raise ValueError("confirmation required")
        return True

    def reviewed(self, row: dict[str, Any] | None) -> dict[str, Any]:
        """Bind the request to one installable and independently verified wheel."""
        if (
            not row
            or row["version_id"] != str(self.version_id)
            or row["sha256"] != self.digest
            or row["name"] != "event_log"
        ):
            raise ConflictError("stale_review")
        if row["row_id"] and row["row_state"] not in ("enabled", "disabled", "failed"):
            raise ConflictError("stale_review")
        if row["plugin_state"] != "listed" or row["version_state"] != "active" or not fits_core(row["core_range"]):
            raise ConflictError("not_installable")
        return row


class GrantResult(BaseResult):
    generation: UUID = Field(description="New approval generation")
    state: str = Field(description="Current installation state")


@meta(description="Authorize the organization journal for this reviewed release", domain=PluginsDomain)
@depends(ApplyEventPeriodsAction, mode=UseCase.extend, description="Publish coverage on the same selection transaction")
@check_roles(AccountRole)
@depends(CheckEventInventoryAction, mode=UseCase.extend, description="Check the reviewed event declarations")
@depends(
    InspectPluginChangeAction,
    mode=UseCase.include,
    description="Check the complete proposed selection before publishing it",
)
@connection(PluginRegistryStorage, key=REGISTRY, description="Current organization and verified releases")
@connection(EventIntakeController, key=INTAKE, description="Selected events extension")
@connection(PluginTokensController, key=PLUGIN_TOKENS_CONNECTION_KEY, description="Verify review proof")
@connection(PresenceRegistryController, key=PRESENCE_CONNECTION_KEY, description="Refresh approved navigation")
class GrantJournalAction(BaseAction[GrantParams, GrantResult]):
    @access_decide("Require an administrator of the addressed organization")
    @context_requires(Ctx.User.user_id)
    async def administrator_access_decide(self, params: GrantParams, box: ToolsBox, connections: Connections, ctx: ContextView) -> Verdict:
        _ = box
        return await administrator_verdict(connections, params.code, str(ctx.get(Ctx.User.user_id)))

    @result_instance("principal", tuple, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Identify the account, session and authorized browser tab")
    @context_requires(Ctx.User.user_id, Ctx.User.session_id, "user.review_tab")
    async def principal_aspect(self, params: GrantParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView) -> dict[str, tuple[str, str, str]]:
        _ = box, state, connections, params
        return {
            "principal": (
                str(ctx.get(Ctx.User.user_id)),
                str(ctx.get(Ctx.User.session_id)),
                str(ctx.get("user.review_tab")),
            )
        }

    @summary_aspect("Rebuild the preview under exclusive access and commit the grant with the installation")
    async def grant_summary(self, params: GrantParams, state: BaseState, box: ToolsBox, connections: Connections) -> GrantResult:
        principal = cast(tuple[str, str, str], state["principal"])
        actor = principal[0]
        store = registry(connections)
        generation = uuid4()
        async with lifecycle(connections, params.code, actor) as (org, when):
            row = await store.plugin_for(org["id"], JOURNAL_ID)
            row = params.reviewed(row)
            key = row["version_id"]
            requirements = await display_requirements(store, [key])
            extension = next((r.installed_version for r in requirements.get(key, []) if r.extension == "events"), None)
            if not extension or not cast(EventIntakeController, connections[INTAKE]).delivery_active:
                raise ConflictError("events_unavailable")
            try:
                review = await box.run(
                    InspectPluginChangeAction,
                    InspectParams(organization=org["id"], target=row["version_id"], operation="grant"),
                    {
                        REGISTRY: registry(connections),
                        INTAKE: connections[INTAKE], PLUGIN_TOKENS_CONNECTION_KEY: connections[PLUGIN_TOKENS_CONNECTION_KEY],
                    },
                )
            except TreeRefusedError as error:
                raise ConflictError("navigation", detail=error.reason) from None
            if review.proposed.blocked:
                raise ConflictError("missing_dependency", missing=list(review.proposed.blocked))
            if review.proposed.cycle:
                raise ConflictError("dependency_cycle", chain=list(review.proposed.cycle))
            plan = await event_preview(
                store,
                org["id"],
                row,
                cast(PluginTokensController, connections[PLUGIN_TOKENS_CONNECTION_KEY]),
                principal,
                extension,
                str(params.installation),
                review=review.review,
                effects=review.effects,
                event_effects=review.event_effects,
            )
            if plan.installation != str(params.installation) or not hmac.compare_digest(params.review, plan.review):
                raise ConflictError("stale_review")
            if await admit(store, row, journal_transition=True):
                await box.run(
                    CheckEventInventoryAction,
                    EventInventoryParams(activation=True, version_id=row["version_id"], digest=row.get("sha256", "")),
                    {REGISTRY: store},
                )
            destination = "installing" if row["row_state"] in (None, "failed") else "enabled"
            if not row["row_id"]:
                await store.insert(
                    "organization_plugin",
                    {
                        "id": plan.installation,
                        "organization_id": org["id"],
                        "plugin_id": row["plugin_id"],
                        "plugin_version_id": key,
                        "installed_by": org["user_id"],
                        "state": "installing",
                        "reason": None,
                        "created_at": when,
                        "updated_at": None,
                    },
                    when,
                    actor,
                    type(self).__name__,
                )
            grant = OrganizationJournalGrantCoreEntity(
                id=uuid4(),
                organization_id=UUID(org["id"]),
                organization_plugin=AssociationOne(id=plan.installation),
                plugin_version=AssociationOne(id=key),
                approved_by=UUID(org["user_id"]),
                ended_by=None,
                wheel_digest=params.digest,
                generation=generation,
                started_at=when,
                ended_at=None,
                created_at=when,
                updated_at=None,
            )
            if plan.generation:
                previous = await store.last_journal_grant(org["id"])
                if not previous or previous.ended_at is not None:
                    raise ConflictError("stale_review")
                current = (
                    str(previous.generation),
                    str(previous.organization_plugin.id),
                    str(previous.plugin_version.id),
                    previous.wheel_digest,
                )
                if current != (plan.generation, plan.installation, key, params.digest):
                    raise ConflictError("stale_review")
                await store.end_journal_grant(previous, org["user_id"], actor, when)
            await store.save_journal_grant(grant, actor)
            if row["row_state"] in ("disabled", "failed"):
                await move(connections, org["id"], plan.installation, destination, actor, type(self).__name__, when)
            if destination == "enabled" and review.event_effects:
                await box.run(ApplyEventPeriodsAction, ApplyEventPeriodsParams(
                    organization=UUID(org["id"]), changed_at=when,
                    selections=review.selections, candidate=review.candidate,
                ), {REGISTRY: store})
        cast(PresenceRegistryController, connections[PRESENCE_CONNECTION_KEY]).invalidate(org["id"])
        return GrantResult(generation=generation, state=destination)
