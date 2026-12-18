"""Stable provider-first assembly shared by registry review and live navigation."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any


def dependency_order(plugins: Sequence[Mapping[str, Any]], needs: Mapping[str, set[str]]) -> list[Mapping[str, Any]]:
    """The plugins with each one's dependencies before it; among equals by name."""
    remaining = sorted(plugins, key=lambda p: str(p["name"]))
    placed: list[Mapping[str, Any]] = []
    done: set[str] = set()
    while remaining:
        ready = [p for p in remaining if needs.get(str(p["passport_id"]), set()) <= done]
        # A cycle never reaches an organization (the installer refuses it); if one did, the rest keep their names' order.
        step = ready[0] if ready else remaining[0]
        placed.append(step)
        done.add(str(step["passport_id"]))
        remaining.remove(step)
    return placed


def roles_of(is_admin: bool) -> list[str]:
    """The core's roles a user carries into a plugin."""
    return ["member", "administrator"] if is_admin else ["member"]
