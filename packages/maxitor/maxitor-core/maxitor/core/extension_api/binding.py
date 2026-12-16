# packages/maxitor/maxitor-core/maxitor/core/extension_api/binding.py
"""A host enters bind(binding) after verification and leaves it on shutdown or failed startup."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import TYPE_CHECKING

from maxitor.core.extension_api.socket import Socket

if TYPE_CHECKING:
    from maxitor.core.extension_api.events import Inspect
    from pydantic import SecretStr


@dataclass(frozen=True, slots=True)
class Binding[Request, Reply]:
    """The extension's own settings, scoped resource operation and approved connections.

    Implement bind as an asynchronous context manager. Use the supplied operations only
    inside its lifetime. The resource operation belongs to the extension's private schema.
    """

    sockets: Mapping[str, Socket]
    settings: Mapping[str, str | SecretStr] = field(repr=False)
    resource: Callable[[Request], Awaitable[Reply]] | None = field(repr=False)

    inspect: Inspect | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "sockets", MappingProxyType(dict(self.sockets)))
        object.__setattr__(self, "settings", MappingProxyType(dict(self.settings)))


type Bind[Request, Reply] = Callable[[Binding[Request, Reply]], AbstractAsyncContextManager[None]]


def resource_action[Params, Result](action: type, *, inspect: type | None = None) -> Callable[[Bind[Params, Result]], Bind[Params, Result]]:
    """Declare the single extension action served by binding.resource.

    Apply this decorator outside @asynccontextmanager on bind. The action must
    declare one storage class from its own package. The host supplies a fresh
    instance using that extension's login and validates the action's parameters.
    """

    def declare(bind: Bind[Params, Result]) -> Bind[Params, Result]:
        if hasattr(bind, "__maxitor_resource_action__"):
            raise ValueError("a binding may declare only one resource action")
        vars(bind)["__maxitor_resource_action__"] = action
        if inspect is not None:
            vars(bind)["__maxitor_inspect_action__"] = inspect
        return bind

    return declare
