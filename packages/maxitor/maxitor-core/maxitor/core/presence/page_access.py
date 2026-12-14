"""Resolve the current page against the same navigation tree and live instance lists as the shell."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import Any
from urllib.parse import quote, unquote

import httpx
from maxitor.core.plugins.actions.pass_request_action import roles_of
from maxitor.core.plugins.organization_tree import organization_tree
from maxitor.core.plugins.plugin_tokens import PluginTokensController
from maxitor.core.plugins.storage.plugins_storage import PluginsStorage
from maxitor.core.plugins.tree_builder import Node, visible


async def includes_instance(
    store: PluginsStorage,
    tokens: PluginTokensController,
    node: Node,
    scope: dict[str, str],
    code: str,
    account: str,
    session: str,
) -> bool:
    """Use today's authorized list, even when the browser is showing a past moment."""
    target = await store.pass_target(code, account, node.owner, "backend")
    if not target or not target["address"] or not node.each_key or not node.each_source:
        return False
    token = tokens.issue(target["passport_id"], account, session, code, roles_of(target["is_admin"]), datetime.now(UTC))
    url = f"{target['address']}/p/{node.owner}/api/{code}/lists/{node.each_source}"
    query = {key: scope[key] for key in node.scope if key in scope}
    query["limit"] = "200"
    async with httpx.AsyncClient(trust_env=False) as client:
        while True:
            response = await client.get(url, params=query, headers={"authorization": f"Bearer {token}"})
            if response.status_code != 200:
                return False
            result = response.json()
            if any(entry["key"] == scope[node.each_key] for entry in result["entries"]):
                return True
            after = result["next"]
            if not isinstance(after, str) or after == query.get("after"):
                return False
            query["after"] = after


async def readable_page(
    store: PluginsStorage,
    tokens: PluginTokensController,
    member: dict[str, Any],
    account: str,
    session: str,
    requested: str,
) -> str | None:
    if requested == "/":
        return "/"
    if (
        not requested.startswith("/")
        or "//" in requested
        or any(unquote(p) in (".", "..") for p in requested.split("/"))
    ):
        return None
    owner, _, path = requested[1:].partition("/")
    parts = path.split("/") if path else []
    if requested.startswith("/core/panel-test/") or requested == "/core/panel-test":
        return requested if member["is_admin"] else None
    nodes, _ = await organization_tree(store, member["id"])
    shown = visible(nodes, frozenset(roles_of(member["is_admin"])))
    by_name = {node.full_name: node for node in shown}
    for node in shown:
        if node.owner != owner or node.page is None:
            continue
        template = node.page.strip("/").split("/") if node.page != "/" else []
        if len(parts) != len(template):
            continue
        scope = {}
        for pattern, part in zip(template, parts, strict=True):
            if pattern.startswith("{") and pattern.endswith("}") and part:
                scope[pattern[1:-1]] = unquote(part)
            elif pattern != part:
                break
        else:
            ancestor: Node | None = node
            try:
                async with asyncio.timeout(3):
                    while ancestor:
                        if ancestor.each_key and (
                            ancestor.each_key not in scope
                            or not await includes_instance(
                                store,
                                tokens,
                                ancestor,
                                scope,
                                member["code"],
                                account,
                                session,
                            )
                        ):
                            return None
                        ancestor = by_name.get(ancestor.parent)
            except (TimeoutError, httpx.HTTPError, KeyError, ValueError, TypeError):
                return None
            canonical = "/".join(quote(unquote(part), safe="-_.!~*'()") for part in parts)
            return f"/{owner}/{canonical}" if canonical else f"/{owner}"
    return None


async def follow_capable(
    store: PluginsStorage, tokens: PluginTokensController, member: dict[str, Any], account: str, session: str, page: str
) -> bool:
    """A writable plugin opts in at its own backend. Legacy versions cannot host a follower."""
    if page == "/" or page.startswith("/core/"):
        return True
    owner = page.split("/")[1]
    code = member["code"]
    target = await store.pass_target(code, account, owner, "backend")
    if not target or not target["address"]:
        return False
    token = tokens.issue(target["passport_id"], account, session, code, roles_of(member["is_admin"]), datetime.now(UTC))
    try:
        async with httpx.AsyncClient(trust_env=False, timeout=3) as client:
            response = await client.get(
                f"{target['address']}/p/{owner}/api/{code}/follow-contract",
                headers={"authorization": f"Bearer {token}"},
            )
        return response.status_code == 200 and response.json() == {"version": 1}
    except (httpx.HTTPError, ValueError):
        return False
