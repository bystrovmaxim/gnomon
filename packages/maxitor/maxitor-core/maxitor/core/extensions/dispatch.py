# packages/maxitor/maxitor-core/maxitor/core/extensions/dispatch.py
"""Per-application bindings between approved extension identities and private AOA reads."""

from collections.abc import AsyncIterator, Awaitable, Callable, Iterable, Mapping
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from types import MappingProxyType
from typing import Any, Never, cast, overload

from maxitor.core.extension_api import Binding, Socket, Version
from maxitor.core.extensions.core_extension_role import CoreExtensionRole
from maxitor.core.extensions.private_action import private_target
from maxitor.core.extensions.registered_socket import RegisteredSocket, check_registry
from maxitor.core.extensions.report_extension_refusal_action import RefusalParams, ReportExtensionRefusalAction
from maxitor_plugin_sdk.core_target import CoreTarget
from maxitor_plugin_sdk.extensions.catalog import Approvals, decide_grants
from maxitor_plugin_sdk.extensions.passport import Passport
from pydantic import SecretStr

from aoa.action_machine.context.context import Context
from aoa.action_machine.context.user_info import UserInfo
from aoa.action_machine.intents.action_schema.action_schema_intent_resolver import ActionSchemaIntentResolver
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult
from aoa.action_machine.runtime.action_product_machine import ActionProductMachine
from aoa.action_machine.runtime.tools_box import ToolsBox


def _context(identity: str) -> Context:
    """Start a new root. A child call inherits only this internal authority."""
    return Context(user=UserInfo(user_id=identity, roles=(CoreExtensionRole,)))


def _empty(action: type) -> BaseParams:
    params = ActionSchemaIntentResolver.resolve_params_type(action)
    if params is None or params.model_fields:
        raise ValueError("a private read must have empty parameters")
    return params()


async def run_private[R: BaseResult](dispatcher: BaseAction[Any, R], box: ToolsBox) -> R:
    """Run only the dispatcher's fixed @depends include with fresh, empty parameters."""
    target = private_target(type(dispatcher))
    return cast(R, await box.run(target, _empty(target)))


class Dispatch:
    """One host, one verified set, at most one live handle per identity.

    The complete grant decision bounds the number of simultaneous connections.
    A slot belongs to an identity, even when its grant contains no read rights.
    """

    def __init__(
        self,
        machine: ActionProductMachine,
        target: CoreTarget,
        registry: Mapping[str, RegisteredSocket],
        passports: Iterable[Passport],
        approvals: Approvals,
    ) -> None:
        candidates = tuple(passports)
        self._registry = MappingProxyType(dict(registry))
        check_registry(target, self._registry)
        self._grants = decide_grants(target, candidates, approvals)
        self._settings = {item.id: dict(item.settings) for item in candidates}
        self._machine = machine
        self._live: dict[str, object] = {}

    async def _deny(self, identity: str, socket: str, reason: str, *, stage: str = "dispatch") -> Never:
        params = RefusalParams(stage=stage, extension_id=identity, socket=socket, reason=reason)
        await self._machine.run(_context(identity), ReportExtensionRefusalAction(), params)
        raise PermissionError(f"{reason}: {identity} {socket}".rstrip()) from None

    async def _check_live(self, identity: str, handle: object, socket: str = "") -> None:
        if self._live.get(identity) is not handle:
            await self._deny(identity, socket, "stale_handle")

    async def _read(
        self, identity: str, name: str, handle: object, right: str, args: tuple[object, ...], kwargs: dict[str, object]
    ) -> object:
        """Fixed host operations share the live handle, authority and result checks."""
        await self._check_live(identity, handle, name)
        if args or kwargs:
            await self._deny(identity, name, "invalid_arguments")
        if right not in self._grants[identity][name]:
            await self._deny(identity, name, "permission_denied")
        action = self._registry[name].operations[right]
        try:
            result = await self._machine.run(_context(identity), action(), _empty(action))
        except Exception:
            # A failing action may carry sensitive validation details. Report only a stable code.
            await self._deny(identity, name, "read_failed")
        await self._check_live(identity, handle, name)
        expected = ActionSchemaIntentResolver.resolve_result_type(action)
        if result.__class__ is not expected or set(vars(result)) != {right}:
            await self._deny(identity, name, "invalid_result")
        return vars(result)[right]

    def _socket(self, identity: str, name: str, handle: object) -> Socket:
        async def read_version(*args: object, **kwargs: object) -> Version:
            value = await self._read(identity, name, handle, "version", args, kwargs)
            if not isinstance(value, str) or not value.strip():
                await self._deny(identity, name, "invalid_result")
            return Version(value)

        return Socket(read_version)

    def _declared_settings(self, identity: str, supplied: Mapping[str, str]) -> dict[str, str | SecretStr]:
        declared = self._settings[identity]
        if supplied.keys() != declared.keys() or not all(isinstance(v, str) and v for v in supplied.values()):
            raise ValueError(f"{identity}: settings do not match the passport")
        return {name: SecretStr(supplied[name]) if secret else supplied[name] for name, secret in declared.items()}

    @overload
    def connect(
        self, identity: str, *, settings: Mapping[str, str] | None = None, resource: None = None
    ) -> AbstractAsyncContextManager[Binding[Never, Never]]: ...

    @overload
    def connect[Request, Reply](
        self, identity: str, *, settings: Mapping[str, str] | None = None, resource: Callable[[Request], Awaitable[Reply]]
    ) -> AbstractAsyncContextManager[Binding[Request, Reply]]: ...

    @asynccontextmanager
    async def connect[Request, Reply](
        self,
        identity: str,
        *,
        settings: Mapping[str, str] | None = None,
        resource: Callable[[Request], Awaitable[Reply]] | None = None,
    ) -> AsyncIterator[Binding[Request, Reply]]:
        """Retire all captured operations on exit, including when the extension fails to bind."""
        if identity not in self._grants:
            await self._deny(identity, "", "unknown_identity", stage="binding")
        if identity in self._live:
            await self._deny(identity, "", "already_connected", stage="binding")
        values = self._declared_settings(identity, settings or {})
        handle = object()
        sockets = {name: self._socket(identity, name, handle) for name in self._grants[identity]}

        async def access(request: Request) -> Reply:
            await self._check_live(identity, handle)
            assert resource is not None
            reply = await resource(request)
            await self._check_live(identity, handle)
            return reply

        self._live[identity] = handle
        try:
            yield Binding(sockets, values, access if resource is not None else None)
        finally:
            del self._live[identity]
