"""Authorize a mounted frame's navigation or a member's direct link without sharing a bearer."""

from __future__ import annotations

from typing import Any, cast
from uuid import UUID

from maxitor.core.actions.account import EmptyResult
from maxitor.core.errors import ConflictError, OrganizationNotFoundError
from maxitor.core.plugins.actions.check_plugin_page_action import CheckPluginPageAction, PageCheckParams
from maxitor.core.plugins.actions.pass_request_action import ORGANIZATION_CODE
from maxitor.core.plugins.actions.read_plugin_access_action import (
    AccessParams,
    LiveAccessResult,
    ReadPluginAccessAction,
)
from maxitor.core.plugins.plugin_tokens import PLUGIN_TOKENS_CONNECTION_KEY, PluginTokensController
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from maxitor.core.presence.registry import PRESENCE_CONNECTION_KEY, PresenceRegistryController
from maxitor.core.roles import AccountRole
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
from aoa.action_machine.model import BaseAction, BaseParams, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class MemberPageParams(BaseParams):
    organization: str = Field(pattern=ORGANIZATION_CODE)
    destination: str = Field(pattern="^/", max_length=2048)
    installations: dict[str, UUID] = Field(default_factory=dict, description="Original page and list installations")


class OpenPluginPageParams(MemberPageParams):
    source: str = Field(pattern="^/", max_length=2048)
    tab: str = Field(min_length=1, max_length=96, repr=False)
    view: int = Field(ge=0)
    tab_revision: int = Field(ge=0)


@meta(description="Authorize an open request from the authenticated live panel", domain=PluginsDomain)
@check_roles(AccountRole)
@connection(PluginRegistryStorage, key=REGISTRY, description="Current membership and registry")
@connection(PluginTokensController, key=PLUGIN_TOKENS_CONNECTION_KEY, description="Host list authorization")
@connection(PresenceRegistryController, key=PRESENCE_CONNECTION_KEY, description="Accepted tab view")
@depends(ReadPluginAccessAction, mode=UseCase.include, description="Compare access before and after reads")
@depends(CheckPluginPageAction, mode=UseCase.include, description="Check source and destination")
class OpenPluginPageAction(BaseAction[OpenPluginPageParams, EmptyResult]):
    @result_instance("access", LiveAccessResult, required=True)  # type: ignore[untyped-decorator]
    @result_instance("source", str, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Obtain the source from the authenticated tab and compare the expected path")
    @context_requires(Ctx.User.user_id, Ctx.User.session_id)
    async def source_aspect(
        self, params: OpenPluginPageParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> dict[str, Any]:
        _ = state
        account, session = str(ctx.get(Ctx.User.user_id)), str(ctx.get(Ctx.User.session_id))
        store = cast(PluginRegistryStorage, connections[REGISTRY])
        registry = cast(PresenceRegistryController, connections[PRESENCE_CONNECTION_KEY])
        async with store.read_period(params.organization) as oid:
            access = await box.run(
                ReadPluginAccessAction, AccessParams(organization=oid, account=account), {REGISTRY: store}
            )
            source = registry.panel_source(params.tab, oid, account, session, params.view, params.tab_revision)
            if source != params.source:
                raise OrganizationNotFoundError("not_found")
        return {"access": access, "source": source}

    @result_instance("access", LiveAccessResult, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Resolve both current pages and item scopes outside locks")
    @context_requires(Ctx.User.user_id, Ctx.User.session_id)
    async def destination_aspect(
        self, params: OpenPluginPageParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> dict[str, Any]:
        access = cast(LiveAccessResult, state["access"])
        await box.run(
            CheckPluginPageAction,
            PageCheckParams(
                access=access,
                code=params.organization,
                account=str(ctx.get(Ctx.User.user_id)),
                session=str(ctx.get(Ctx.User.session_id)),
                page=params.destination,
                source=cast(str, state["source"]),
                installations=params.installations,
            ),
            {REGISTRY: connections[REGISTRY], PLUGIN_TOKENS_CONNECTION_KEY: connections[PLUGIN_TOKENS_CONNECTION_KEY]},
        )
        return {"access": access}

    @summary_aspect("Fence late list responses against the active tab and selected periods")
    @context_requires(Ctx.User.user_id, Ctx.User.session_id)
    async def open_summary(
        self, params: OpenPluginPageParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> EmptyResult:
        account, session = str(ctx.get(Ctx.User.user_id)), str(ctx.get(Ctx.User.session_id))
        store = cast(PluginRegistryStorage, connections[REGISTRY])
        registry = cast(PresenceRegistryController, connections[PRESENCE_CONNECTION_KEY])
        async with store.read_period(params.organization) as oid:
            access = await box.run(
                ReadPluginAccessAction, AccessParams(organization=oid, account=account), {REGISTRY: store}
            )
            if (
                registry.panel_source(params.tab, oid, account, session, params.view, params.tab_revision)
                != params.source
                or access != state["access"]
            ):
                raise ConflictError("view_changed")
        return EmptyResult()


@meta(description="Check a direct member link under current authority", domain=PluginsDomain)
@check_roles(AccountRole)
@connection(PluginRegistryStorage, key=REGISTRY, description="Current membership and registry")
@connection(PluginTokensController, key=PLUGIN_TOKENS_CONNECTION_KEY, description="Host list authorization")
@depends(ReadPluginAccessAction, mode=UseCase.include, description="Check member and selection periods")
@depends(CheckPluginPageAction, mode=UseCase.include, description="Check the current destination")
class ReadMemberPageAction(BaseAction[MemberPageParams, EmptyResult]):
    @result_instance("access", LiveAccessResult, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Resolve the destination as a member without an initiating plugin")
    @context_requires(Ctx.User.user_id, Ctx.User.session_id)
    async def read_aspect(
        self, params: MemberPageParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> dict[str, Any]:
        _ = state
        store = cast(PluginRegistryStorage, connections[REGISTRY])
        account = str(ctx.get(Ctx.User.user_id))
        async with store.read_period(params.organization) as oid:
            access = await box.run(
                ReadPluginAccessAction, AccessParams(organization=oid, account=account), {REGISTRY: store}
            )
        await box.run(
            CheckPluginPageAction,
            PageCheckParams(
                access=access,
                code=params.organization,
                account=account,
                session=str(ctx.get(Ctx.User.session_id)),
                page=params.destination,
                installations=params.installations,
            ),
            connections,
        )
        return {"access": access}

    @summary_aspect("Confirm the member still has the same selection after any external reads")
    @context_requires(Ctx.User.user_id)
    async def read_summary(
        self, params: MemberPageParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> EmptyResult:
        previous = cast(LiveAccessResult, state["access"])
        if any(node.each_key for node in previous.decision.visible):
            store = cast(PluginRegistryStorage, connections[REGISTRY])
            async with store.read_period(params.organization) as oid:
                current = await box.run(
                    ReadPluginAccessAction,
                    AccessParams(organization=oid, account=str(ctx.get(Ctx.User.user_id))),
                    {REGISTRY: store},
                )
                if current != previous:
                    raise ConflictError("view_changed")
        return EmptyResult()
