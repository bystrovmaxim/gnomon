# packages/maxitor/maxitor-core/maxitor/core/plugins/actions/pass_request_action.py
"""
PassRequestAction — the gateway's question for every request to a plugin: may it pass, and where to.

::

    POST /api/v1/gateway/pass   {plugin, organization, kind}   (the session cookie)
        an active user of the organization, the plugin enabled there ──► the plugin token, with the person's roles in
                                                                         the core there, and the process's inner address
        anything else ──► 404, the same as for an organization that does not exist
        enabled, but its process does not accept ──► 502 not_running

Only the core's own application asks: its gateway refuses this address from outside the site. The roles come from
the core's tables, never from the request: ``member`` for every active user, ``administrator`` added for the
organization's administrator.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal, cast
from uuid import UUID

from maxitor.core.errors import OrganizationNotFoundError, PluginNotRunningError
from maxitor.core.extensions.event_intake import INTAKE, EventIntakeController
from maxitor.core.plugins.actions.check_plugin_page_action import CheckPluginPageAction, PageCheckParams
from maxitor.core.plugins.actions.read_plugin_access_action import (
    AccessParams,
    ReadPluginAccessAction,
)
from maxitor.core.plugins.plugin_tokens import PLUGIN_TOKENS_CONNECTION_KEY, PluginTokensController
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from maxitor.core.presence.registry import PRESENCE_CONNECTION_KEY, PresenceRegistryController
from maxitor.core.roles import AccountRole
from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID
from pydantic import Field

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.context.ctx_constants import Ctx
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

#: A plugin's name in an address, as its passport allows it.
PLUGIN_NAME = r"^[a-z][a-z0-9_]{0,30}$"
#: An organization's address code.
ORGANIZATION_CODE = r"^[a-z0-9][a-z0-9-]{0,62}$"


class PassParams(BaseParams):
    """The request the gateway asks about."""

    plugin: str = Field(pattern=PLUGIN_NAME, description="The plugin's name, the segment after /p/")
    organization: str = Field(pattern=ORGANIZATION_CODE, description="The organization's address code from the path")
    page: str | None = Field(default=None, max_length=2048)
    asset: bool = False
    installations: dict[str, UUID] = Field(default_factory=dict, description="Installations captured by the requesting page")
    method: str | None = Field(default=None, pattern="^[A-Z]{3,12}$")
    write: bool = False
    tab: str | None = Field(default=None, max_length=96, repr=False)
    tab_revision: int | None = Field(default=None, ge=0)
    kind: Literal["backend", "frontend"] = Field(description="backend for /p/<name>/api/**, frontend otherwise")


class PassResult(BaseResult):
    """Where the request goes and as whom."""

    token: str = Field(description="The plugin token: the person, the organization and the roles, for 60 seconds")
    address: str = Field(description="The process's inner address, http://127.0.0.1:<port>")
    passport_id: str = Field(description="The plugin's id from its passport, the token's audience")
    organization: str = Field(description="The organization's address code")
    roles: list[str] = Field(description="The person's roles in the core there: member, and administrator")


@meta(description="Check an organization session and issue a plugin request credential", domain=PluginsDomain)
@check_roles(AccountRole)
@depends(ReadPluginAccessAction, mode=UseCase.include, description="Resolve live access")
@depends(CheckPluginPageAction, mode=UseCase.extend, description="Check frontend routes and list ancestors")
@connection(PluginRegistryStorage, key=REGISTRY, description="Guarded plugin selection")
@connection(EventIntakeController, key=INTAKE, description="Journal service")
@connection(PresenceRegistryController, key=PRESENCE_CONNECTION_KEY, description="Current tab")
@connection(PluginTokensController, key=PLUGIN_TOKENS_CONNECTION_KEY, description="Core signing key")
class PassRequestAction(BaseAction[PassParams, PassResult]):
    @result_instance("checked", list, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Require the page of the selected frontend before passing a protected route")
    @context_requires(Ctx.User.user_id, Ctx.User.session_id)
    async def page_aspect(
        self, params: PassParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> dict[str, Any]:
        _ = state
        if params.kind != "frontend" or params.asset:
            return {"checked": []}
        store = cast(PluginRegistryStorage, connections[REGISTRY])
        account = str(ctx.get(Ctx.User.user_id))
        async with store.read_period(params.organization) as oid:
            access = await box.run(
                ReadPluginAccessAction, AccessParams(organization=oid, account=account), {REGISTRY: store}
            )
            target = access.named(params.plugin)
            if not params.page:
                process = await store.running(target.version_id, params.kind)
                if not process or not process.address:
                    raise PluginNotRunningError("not_running")
                raise OrganizationNotFoundError("not_found")
            if params.page.split("/")[1:2] != [params.plugin]:
                raise OrganizationNotFoundError("not_found")
        await box.run(
            CheckPluginPageAction,
            PageCheckParams(
                access=access,
                account=account,
                session=str(ctx.get(Ctx.User.session_id)),
                code=params.organization,
                page=params.page,
                installations=params.installations,
            ),
            {REGISTRY: store, PLUGIN_TOKENS_CONNECTION_KEY: connections[PLUGIN_TOKENS_CONNECTION_KEY]},
        )
        return {"checked": [access]}

    @result_instance("write", bool, required=True)  # type: ignore[untyped-decorator]
    @result_instance("checked", list, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Derive write intent from the request method")
    async def method_aspect(
        self, params: PassParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        _ = box, connections
        return {
            "write": params.write or params.method not in (None, "GET", "HEAD", "OPTIONS"),
            "checked": state["checked"],
        }

    @summary_aspect("Recheck the selected period, grant and tab before resolving the process and signing")
    @context_requires(Ctx.User.user_id, Ctx.User.session_id)
    async def pass_summary(
        self, params: PassParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> PassResult:
        store = cast(PluginRegistryStorage, connections[REGISTRY])
        account = str(ctx.get(Ctx.User.user_id))
        session = str(ctx.get(Ctx.User.session_id))
        registry = cast(PresenceRegistryController, connections[PRESENCE_CONNECTION_KEY])
        tokens = cast(PluginTokensController, connections[PLUGIN_TOKENS_CONNECTION_KEY])
        async with store.read_period(params.organization) as oid:
            access = await box.run(
                ReadPluginAccessAction, AccessParams(organization=oid, account=account), {REGISTRY: store}
            )
            if state["checked"] and state["checked"] != [access]:
                raise OrganizationNotFoundError("not_found")
            target = access.named(params.plugin)
            original = params.installations.get(target.name)
            if (original is not None and str(original) != target.installation) or (
                params.kind == "backend" and target.name in access.reinstalled and original is None
            ):
                raise OrganizationNotFoundError("not_found")
            journal = None
            if target.passport_id == JOURNAL_ID or target.generation:
                if not (
                    target.generation
                    and "administrator" in access.roles
                    and cast(EventIntakeController, connections[INTAKE]).delivery_active
                ):
                    raise OrganizationNotFoundError("not_found")
                journal = {
                    "grant": target.generation,
                    "installation": target.installation,
                    "release": target.version_id,
                    "organization": oid,
                }
            registry.require_request(oid, account, session, params.tab, params.tab_revision, bool(state["write"]))
            process = await store.running(target.version_id, params.kind)
            if not process or not process.address:
                raise PluginNotRunningError("not_running")
            roles = list(access.roles)
            token = tokens.issue(
                target.passport_id,
                account,
                session,
                params.organization,
                roles,
                datetime.now(UTC),
                authority=access.authorities[target.installation],
                tab=params.tab,
                tab_revision=params.tab_revision or 0,
                journal=journal,
                binding=tokens.review_proof(access.identity(target)),
                edges=tokens.review_proof(access.direct_periods(target)),
            )
            return PassResult(
                token=token,
                address=process.address,
                passport_id=target.passport_id,
                organization=params.organization,
                roles=roles,
            )
