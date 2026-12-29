"""Resolve the current page against the same navigation tree and live instance lists as the shell."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any
from urllib.parse import unquote

import httpx
from maxitor.core.errors import PluginNotRunningError
from maxitor.core.plugins.organization_tree import roles_of
from maxitor.core.plugins.plugin_tokens import PluginTokensController
from maxitor.core.plugins.storage.plugins_storage import PluginsStorage
from maxitor.core.plugins.tree_builder import Node


async def instance_in_list(address: str, token: str, node: Node, scope: dict[str, str], code: str) -> bool:
    """Only a complete list can establish absence. Do not follow redirects with a host credential."""
    if not node.each_key or node.each_key not in scope:
        return False
    url = f"{address}/p/{node.owner}/api/{code}/lists/{node.each_source}"
    query = {key: scope[key] for key in node.scope if key in scope}
    query["limit"] = "200"
    cursors: set[str] = set()
    try:
        async with asyncio.timeout(3), httpx.AsyncClient(trust_env=False) as client:
            while True:
                response = await client.get(url, params=query, headers={"authorization": f"Bearer {token}"})
                if response.status_code in (401, 403, 404):
                    return False
                if response.status_code != 200:
                    raise PluginNotRunningError("list_unavailable")
                data = response.json()
                if not isinstance(data["entries"], list):
                    raise ValueError
                if any(entry["key"] == scope[node.each_key] for entry in data["entries"]):
                    return True
                cursor = data["next"]
                if cursor is None:
                    return False
                if not isinstance(cursor, str) or not cursor or cursor in cursors:
                    raise ValueError
                cursors.add(cursor)
                query["after"] = cursor
    except (TimeoutError, httpx.HTTPError, KeyError, ValueError, TypeError) as exc:
        raise PluginNotRunningError("list_unavailable") from exc


def match_page(page: str, parts: list[str]) -> dict[str, str] | None:
    template = page.strip("/").split("/") if page != "/" else []
    if len(parts) != len(template):
        return None
    scope = {}
    for pattern, part in zip(template, parts, strict=True):
        if pattern.startswith("{") and pattern.endswith("}") and part:
            scope[pattern[1:-1]] = unquote(part)
        elif pattern != part:
            return None
    return scope


PageAccess = Callable[[str, str, str, str, str], Awaitable[bool]]


async def readable_page(
    check: PageAccess | None, member: dict[str, Any], account: str, session: str, requested: str, query: str
) -> str | None:
    if requested == "/":
        return "/"
    if requested.startswith("/core/panel-test/") or requested == "/core/panel-test":
        return requested if member["is_admin"] else None
    if check and await check(member["code"], account, session, requested, query):
        return requested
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
        if response.status_code != 200:
            return False
        # JSON true and 1.0 compare equal to 1 in Python. Only the integer declares this protocol.
        contract = response.json()
        return contract == {"version": 1} and not isinstance(contract["version"], (bool, float))
    except (httpx.HTTPError, ValueError):
        return False
