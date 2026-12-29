"""Check the exact name and reserve a tab's one-use proof before any lifecycle change."""

from typing import Any, cast
from uuid import UUID

from maxitor.core.errors import ConflictError, OrganizationNotFoundError
from maxitor.core.plugins.actions.request_install_action import PluginParams
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY
from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import PluginRegistryStorageWrapper
from maxitor.core.presence.registry import PRESENCE_CONNECTION_KEY, PresenceRegistryController
from maxitor.core.roles import AccountRole
from pydantic import Field

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.context.ctx_constants import Ctx
from aoa.action_machine.intents.access_control import FORBIDDEN_OBJECT, Allowed, Verdict
from aoa.action_machine.intents.access_decide import access_decide
from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class RemovalConfirmationParams(PluginParams):
    installation_id: UUID = Field(description="Installation observed in the review")
    name: str = Field(min_length=1, max_length=200, description="Exact name entered by the administrator")
    review: str = Field(pattern=r"^[0-9a-f]{64}$", description="One-use removal proof", repr=False)


class CheckedRemovalReviewResult(BaseResult):
    identity: str = Field(description="Consumed private identity for a subsequent guarded comparison", repr=False)


@meta(description="Consume the exact removal review once before checking the final obligations", domain=PluginsDomain)
@check_roles(AccountRole)
@connection(PluginRegistryStorageWrapper, key=REGISTRY, description="Current administrator and exact installation")
@connection(PresenceRegistryController, key=PRESENCE_CONNECTION_KEY, description="Only this tab's current review")
class CheckRemovalReviewAction(BaseAction[RemovalConfirmationParams, CheckedRemovalReviewResult]):
    """The check has no power to change an installation or authorize deletion."""

    @access_decide("Require a current administrator before looking up an installation")
    @context_requires(Ctx.User.user_id)
    async def administrator_access_decide(
        self, params: RemovalConfirmationParams, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> Verdict:
        store = cast(PluginRegistryStorageWrapper, connections[REGISTRY])
        org = await store.gateway_organization(params.code)
        member = await store.active_member(org.id, str(ctx.get(Ctx.User.user_id))) if org else None
        return Allowed() if member and member.is_admin else FORBIDDEN_OBJECT

    @result_instance("organization", str, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Resolve the current installation and allow exact-name correction before consumption")
    @context_requires(Ctx.User.user_id)
    async def name_aspect(
        self, params: RemovalConfirmationParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> dict[str, Any]:
        store = cast(PluginRegistryStorageWrapper, connections[REGISTRY])
        org = await store.gateway_organization(params.code)
        if not org:
            raise OrganizationNotFoundError("not_found")
        selected = next((s for s in await store.selections(org.id) if s.id == str(params.installation_id)), None)
        if not selected or selected.state.current_state not in ("enabled", "disabled"):
            raise ConflictError("not_removable")
        versions = await store.releases([selected.plugin_version_id])
        plugin = versions[0].plugin.entity if len(versions) == 1 else None
        if not plugin or plugin.passport_id != params.passport_id or plugin.id != selected.plugin_id:
            raise ConflictError("stale_review")
        if plugin.name != params.name:
            raise ConflictError("name_mismatch")
        return {"organization": org.id}

    @summary_aspect("Take the matching identity without running a worker or changing the registry")
    @context_requires(Ctx.User.user_id, Ctx.User.session_id, "user.review_tab", "user.review_revision")
    async def consume_summary(
        self, params: RemovalConfirmationParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> CheckedRemovalReviewResult:
        presence = cast(PresenceRegistryController, connections[PRESENCE_CONNECTION_KEY])
        identity = presence.consume_removal_review(
            str(state["organization"]), str(ctx.get(Ctx.User.user_id)), str(ctx.get(Ctx.User.session_id)),
            str(ctx.get("user.review_tab")), int(ctx.get("user.review_revision")), str(params.installation_id), params.review,
        )
        return CheckedRemovalReviewResult(identity=identity)
