# packages/maxitor/maxitor-core/maxitor/core/extensions/dispatch.py
"""Per-application bindings between approved extension identities and private AOA reads."""

from collections.abc import AsyncIterator, Awaitable, Callable, Iterable, Mapping
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from types import MappingProxyType
from typing import Any, Never, cast, overload

from maxitor.core.extension_api import Binding, Socket, Version
from maxitor.core.extension_api.events import (
    EnabledParams,
    EnabledResult,
    Inspect,
    InspectParams,
    InspectResult,
    VersionParams,
    VersionResult,
)
from maxitor.core.extensions.core_extension_role import CoreExtensionRole
from maxitor.core.extensions.event_intake import INTAKE, EventIntakeController
from maxitor.core.extensions.event_read_scope import ReadScope, current
from maxitor.core.extensions.private_action import private_target
from maxitor.core.extensions.registered_socket import RegisteredSocket, ServiceRight, check_registry
from maxitor.core.extensions.report_extension_refusal_action import RefusalParams, ReportExtensionRefusalAction
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY
from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import PluginRegistryStorageWrapper
from maxitor.core.plugins.storage.plugins_storage import PLUGINS_CONNECTION_KEY
from maxitor_plugin_sdk.core_target import CoreTarget
from maxitor_plugin_sdk.extensions.catalog import Approvals, decide_grants
from maxitor_plugin_sdk.extensions.passport import Passport
from pydantic import SecretStr

from aoa.action_machine.context.context import Context
from aoa.action_machine.context.user_info import UserInfo
from aoa.action_machine.intents.action_schema.action_schema_intent_resolver import ActionSchemaIntentResolver
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult
from aoa.action_machine.resources import Connections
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
        *,
        intake: EventIntakeController | None = None,
    ) -> None:
        candidates = tuple(passports)
        self._registry = MappingProxyType(dict(registry))
        check_registry(target, self._registry)
        self._grants = decide_grants(target, candidates, approvals)
        self._settings = {item.id: dict(item.settings) for item in candidates}
        self._machine = machine
        self._intake = intake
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
        if isinstance(action, ServiceRight):
            await self._deny(identity, name, "permission_denied")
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

    async def _checked_event_scope(
        self,
        identity: str,
        handle: object,
        params: EnabledParams | VersionParams,
    ) -> tuple[ReadScope, str]:
        """Bind a live handle to one writer and the offer already approved in this scope."""
        name = "core-reads"
        await self._check_live(identity, handle, name)
        scope = current.get()
        if not scope or not scope.active or params.writer != scope.writer:
            await self._deny(identity, name, "permission_denied")
        if scope.handle is None:
            scope.handle = handle
        if scope.handle is not handle:
            await self._deny(identity, name, "permission_denied")
        right = "enabled-plugins" if isinstance(params, EnabledParams) else "version-events"
        if right not in self._grants[identity][name]:
            await self._deny(identity, name, "permission_denied")
        if isinstance(params, EnabledParams):
            if params.organization != scope.organization:
                await self._deny(identity, name, "permission_denied")
        elif (
            (params.owner, params.release) not in scope.allowed
            or (params.event, params.channel, params.level) != scope.offer
        ):
            await self._deny(identity, name, "permission_denied")
        return scope, right

    async def _event_read(
        self, identity: str, handle: object, params: EnabledParams | VersionParams
    ) -> EnabledResult | VersionResult:
        name = "core-reads"
        scope, right = await self._checked_event_scope(identity, handle, params)
        action = self._registry[name].operations[right]
        if isinstance(action, ServiceRight):
            await self._deny(identity, name, "permission_denied")
        target = private_target(action)
        if params.__class__ is not ActionSchemaIntentResolver.resolve_params_type(target):
            await self._deny(identity, name, "invalid_arguments")
        resources: Connections = {PLUGINS_CONNECTION_KEY: scope.store}
        if isinstance(params, VersionParams):
            if self._intake is None:
                await self._deny(identity, name, "read_failed")
            resources[INTAKE] = self._intake
        else:
            # Borrow the organization guard and the caller's database role. Never open a second registry session here.
            resources[REGISTRY] = PluginRegistryStorageWrapper(scope.store)
        result = await self._machine.run(_context(identity), action(), params, resources)
        await self._check_live(identity, handle, name)
        if not scope.active or result.__class__ is not ActionSchemaIntentResolver.resolve_result_type(target):
            await self._deny(identity, name, "invalid_result")
        return await self._checked_event_result(identity, scope, params, result)

    async def _checked_event_result(
        self, identity: str, scope: ReadScope, params: EnabledParams | VersionParams, result: object
    ) -> EnabledResult | VersionResult:
        """Only the approved directory can authorize a subsequent version read."""
        if isinstance(result, EnabledResult):
            if not isinstance(params, EnabledParams) or result.organization != scope.organization:
                await self._deny(identity, "core-reads", "invalid_result")
            scope.allowed = {
                (item.key, item.release): tuple(sorted({index for match in item.coverage for index in match.ordinals}))
                for item in result.candidates
            }
            scope.allowed[scope.writer, scope.release] = ()
            return result
        if (
            not isinstance(params, VersionParams)
            or not isinstance(result, VersionResult)
            or result.owner != params.owner
            or result.release != params.release
        ):
            await self._deny(identity, "core-reads", "invalid_result")
        return result

    def _socket(self, identity: str, name: str, handle: object) -> Socket:
        async def read_version(*args: object, **kwargs: object) -> Version:
            value = await self._read(identity, name, handle, "version", args, kwargs)
            if not isinstance(value, str) or not value.strip():
                await self._deny(identity, name, "invalid_result")
            return Version(value)

        if name != "core-reads":
            return Socket(read_version)

        async def enabled(request: EnabledParams) -> EnabledResult:
            return cast(EnabledResult, await self._event_read(identity, handle, request))

        async def declarations(request: VersionParams) -> VersionResult:
            return cast(VersionResult, await self._event_read(identity, handle, request))

        return Socket(read_version, enabled_plugins=enabled, version_events=declarations)

    def _declared_settings(self, identity: str, supplied: Mapping[str, str]) -> dict[str, str | SecretStr]:
        declared = self._settings[identity]
        if supplied.keys() != declared.keys() or not all(isinstance(v, str) and v for v in supplied.values()):
            raise ValueError(f"{identity}: settings do not match the passport")
        return {name: SecretStr(supplied[name]) if secret else supplied[name] for name, secret in declared.items()}

    @overload
    def connect(
        self,
        identity: str,
        *,
        settings: Mapping[str, str] | None = None,
        resource: None = None,
        inspect: Inspect | None = None,
    ) -> AbstractAsyncContextManager[Binding[Never, Never]]: ...

    @overload
    def connect[Request, Reply](
        self,
        identity: str,
        *,
        settings: Mapping[str, str] | None = None,
        resource: Callable[[Request], Awaitable[Reply]],
        inspect: Inspect | None = None,
    ) -> AbstractAsyncContextManager[Binding[Request, Reply]]: ...

    @asynccontextmanager
    async def connect[Request, Reply](
        self,
        identity: str,
        *,
        settings: Mapping[str, str] | None = None,
        resource: Callable[[Request], Awaitable[Reply]] | None = None,
        inspect: Inspect | None = None,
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

        async def inspect_batch(request: InspectParams) -> InspectResult:
            await self._check_live(identity, handle, "events-accept")
            if inspect is None or "inspect" not in self._grants[identity].get("events-accept", ()):
                await self._deny(identity, "events-accept", "permission_denied")
            result = await inspect(request)
            await self._check_live(identity, handle, "events-accept")
            return result

        self._live[identity] = handle
        try:
            yield Binding(sockets, values, access if resource is not None else None, inspect_batch if inspect else None)
        finally:
            del self._live[identity]
