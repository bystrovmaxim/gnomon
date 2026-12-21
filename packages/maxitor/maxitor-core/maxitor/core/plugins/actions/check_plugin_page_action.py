"""Resolve a normalized page and every inherited item through today's authorized lists."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, cast
from urllib.parse import quote, unquote
from uuid import UUID

from maxitor.core.errors import OrganizationNotFoundError, PluginNotRunningError
from maxitor.core.plugins.actions.read_plugin_access_action import LiveAccessResult
from maxitor.core.plugins.plugin_tokens import PLUGIN_TOKENS_CONNECTION_KEY, PluginTokensController
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY
from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import PluginRegistryStorageWrapper
from maxitor.core.plugins.tree_builder import Node
from maxitor.core.presence.page_access import instance_in_list, match_page
from maxitor.core.roles import AccountRole
from pydantic import Field

from aoa.action_machine.auth import GuestRole
from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class PageCheckParams(BaseParams):
    access: LiveAccessResult
    code: str
    account: str
    session: str
    page: str = Field(min_length=1, max_length=2048)
    source: str | None = None
    installations: dict[str, UUID] = Field(default_factory=dict, description="Original owners of scoped page objects")


class PageCheckResult(BaseResult):
    page: str


@meta(description="Check a visible plugin page and its complete ancestor chain", domain=PluginsDomain)
@check_roles(AccountRole, GuestRole)
@connection(PluginRegistryStorageWrapper, key=REGISTRY, description="Addresses for approved list owners")
@connection(PluginTokensController, key=PLUGIN_TOKENS_CONNECTION_KEY, description="Host-only list reads")
class CheckPluginPageAction(BaseAction[PageCheckParams, PageCheckResult]):
    @result_instance("pages", list, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Identify direct cross-owner navigation before resolving paths")
    async def owners_aspect(
        self, params: PageCheckParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        _ = state, box, connections
        pages = [params.page]
        if params.source and params.source != params.page:
            pages.insert(0, params.source)
        for requested in pages:
            if not requested.startswith("/") or any(c in requested for c in ("?", "#", "\\", "//")):
                raise OrganizationNotFoundError("not_found")
            _, *parts = requested[1:].split("/")
            for part in parts:
                decoded = unquote(part)
                if (
                    not decoded
                    or decoded in (".", "..")
                    or any(c in decoded for c in ("/", "\\", "\0"))
                    or quote(decoded, safe="-_.!~*'()") != part
                ):
                    raise OrganizationNotFoundError("not_found")
        if params.source:
            owner = params.source.split("/")[1]
            target = params.page.split("/")[1]
            current = params.access.named(owner)
            if target not in (owner, "core") and params.access.named(target).passport_id not in params.access.providers(
                current.passport_id
            ):
                raise OrganizationNotFoundError("not_found")
        return {"pages": pages}

    @result_instance("lookups", list, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Match current role-visible routes and collect every list key on the path")
    async def routes_aspect(
        self, params: PageCheckParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        _ = box, connections
        visible = {n.full_name: n for n in params.access.shown}
        lookups: list[tuple[Node, dict[str, str]]] = []
        for requested in cast(list[str], state["pages"]):
            owner, *parts = requested[1:].split("/")
            for node in visible.values():
                if (
                    node.owner == owner
                    and node.page is not None
                    and (scope := match_page(node.page, parts)) is not None
                ):
                    ancestor: Node | None = node
                    chain = []
                    while ancestor:
                        if ancestor.each_key and ancestor.each_key not in scope:
                            raise OrganizationNotFoundError("not_found")
                        if ancestor.each_key:
                            chain.append((ancestor, scope))
                        ancestor = visible.get(ancestor.parent)
                    for name in {owner, *(entry.owner for entry, _ in chain)} - {"core"}:
                        bound = params.installations.get(name)
                        if bound is not None and str(bound) != params.access.named(name).installation:
                            raise OrganizationNotFoundError("not_found")
                        if scope and name in params.access.reinstalled and bound is None:
                            raise OrganizationNotFoundError("not_found")
                    lookups.extend(reversed(chain))
                    break
            else:
                raise OrganizationNotFoundError("not_found")
        return {"lookups": lookups}

    @summary_aspect("Check current item visibility outside lifecycle locks")
    async def page_summary(
        self, params: PageCheckParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> PageCheckResult:
        _ = box
        registry = cast(PluginRegistryStorageWrapper, connections[REGISTRY])
        tokens = cast(PluginTokensController, connections[PLUGIN_TOKENS_CONNECTION_KEY])
        for node, scope in cast(list[tuple[Node, dict[str, str]]], state["lookups"]):
            owner = params.access.named(node.owner)
            process = await registry.running(owner.version_id, "backend")
            if not process or not process.address:
                raise PluginNotRunningError("not_running")
            token = tokens.issue(
                owner.passport_id,
                params.account,
                params.session,
                params.code,
                list(params.access.roles),
                datetime.now(UTC),
                authority=params.access.authorities[owner.installation],
            )
            if not await instance_in_list(process.address, token, node, scope, params.code):
                raise OrganizationNotFoundError("not_found")
        return PageCheckResult(page=params.page)
