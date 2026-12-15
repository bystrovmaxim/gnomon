# packages/maxitor/maxitor-core/maxitor/core/extension_api/socket.py
"""Fixed operations bound by the host. The caller never selects an action."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from maxitor.core.extension_api.version import Version


@dataclass(frozen=True, slots=True)
class Socket:
    """One approved connection. The host rechecks the grant at each invocation."""

    read_version: Callable[[], Awaitable[Version]]
