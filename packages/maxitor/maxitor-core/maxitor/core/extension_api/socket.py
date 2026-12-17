# packages/maxitor/maxitor-core/maxitor/core/extension_api/socket.py
"""Fixed operations bound by the host. The caller never selects an action."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from maxitor.core.extension_api.events import EnabledParams, EnabledResult, VersionParams, VersionResult

from maxitor.core.extension_api.version import Version


@dataclass(frozen=True, slots=True)
class Socket:
    """One approved connection. The host rechecks the grant at each invocation."""

    read_version: Callable[[], Awaitable[Version]]
    enabled_plugins: Callable[["EnabledParams"], Awaitable["EnabledResult"]] | None = field(default=None, kw_only=True)
    version_events: Callable[["VersionParams"], Awaitable["VersionResult"]] | None = field(default=None, kw_only=True)
