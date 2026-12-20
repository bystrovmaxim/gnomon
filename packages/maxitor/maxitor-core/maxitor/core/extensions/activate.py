# packages/maxitor/maxitor-core/maxitor/core/extensions/activate.py
"""Enter an entire verified set under the deployment guard and retain bindings through shutdown."""

import sys
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AsyncExitStack, asynccontextmanager
from importlib.machinery import PathFinder
from pathlib import Path
from typing import Any, cast

from maxitor.core.extension_api import Bind
from maxitor.core.extension_api.delivery import OPERATIONS
from maxitor.core.extension_api.events import (
    OPTIONAL_EVENTS_RANGE,
    InspectParams,
    InspectResult,
    IntakeParams,
    IntakeResult,
)
from maxitor.core.extensions.dispatch import Dispatch
from maxitor.core.extensions.event_intake import EventIntakeController
from maxitor.core.extensions.extension_runtime import ExtensionRuntime
from maxitor.core.extensions.migrate import apply_pending
from maxitor.core.extensions.preflight import Plan, Prepared, preflight
from maxitor.core.extensions.selection import Selection
from maxitor_plugin_sdk.compat import within
from maxitor_plugin_sdk.events.machine import EventMachine
from pydantic import SecretStr

from aoa.action_machine.context.context import Context
from aoa.action_machine.context.env_decorator import env
from aoa.action_machine.context.user_info import UserInfo
from aoa.action_machine.intents.action_schema.action_schema_intent_resolver import ActionSchemaIntentResolver
from aoa.action_machine.model import BaseAction
from aoa.action_machine.resources import BaseResource, PerCallConnection
from aoa.action_machine.resources.connection_scope import connection_scope
from aoa.action_machine.resources.postgres import PostgresStorage
from aoa.action_machine.runtime.action_product_machine import ActionProductMachine


def _origin(item: Prepared, site: Path) -> None:
    """Resolve the whole module chain without importing a parent package."""
    paths = sys.path
    parts: list[str] = []
    for part in item.candidate.point.module.split("."):
        parts.append(part)
        name = ".".join(parts)
        spec = PathFinder.find_spec(name, paths)
        module = sys.modules.get(name)
        if spec is None or spec.origin is None:
            raise ValueError(f"{item.entry.id}: missing installed module {name}")
        file = site.joinpath(*parts)
        if Path(spec.origin) not in {file.with_suffix(".py"), file / "__init__.py"} or (
            module is not None and getattr(module, "__file__", None) != spec.origin
        ):
            raise ValueError(f"{item.entry.id}: wrong installed origin for {name}")
        paths = list(spec.submodule_search_locations or ())


def _load(plan: Plan) -> list[Bind[Any, Any]]:
    for item in plan.items:
        _origin(item, plan.selection.site)
    bindings = []
    for item in plan.items:
        try:
            bind = item.candidate.point.load()
            if not callable(bind):
                raise TypeError
        except Exception:
            raise ValueError(f"{item.entry.id}: import of verified entry point failed") from None
        bindings.append(bind)
    return bindings


def _context(item: Prepared) -> type[Context]:
    """Each identity gets its own provider class for the lifetime of this application."""

    class ExtensionContext(Context):
        """Only this passport's declared values can be requested with context_requires."""

    for key, secret in item.candidate.passport.settings.items():
        value = item.candidate.settings[key]
        env(key, SecretStr(value) if secret else value)(ExtensionContext)
    return ExtensionContext


def _operation(
    item: Prepared,
    bind: Bind[Any, Any],
    machine: ActionProductMachine,
    *,
    inspect: bool = False,
    operation: str = "resource",
) -> Callable[[Any], Awaitable[Any]] | None:
    if inspect:
        operation = "inspect"
    action = getattr(bind, f"__maxitor_{operation}_action__", None)
    if action is None:
        return None
    package = item.candidate.package
    declarations: tuple[Any, ...] = tuple(getattr(action, "_connection_info", ()))
    if not isinstance(action, type) or not issubclass(action, BaseAction) or len(declarations) != 1:
        raise ValueError(f"{item.entry.id}: expected one resource action and one connection")
    info = declarations[0]
    for owner in (action, info.cls):
        if owner.__module__ != package and not owner.__module__.startswith(package + "."):
            raise ValueError(f"{item.entry.id}: resource action and storage must belong to {package}")
    if not issubclass(info.cls, PostgresStorage):
        raise ValueError(f"{item.entry.id}: expected private PostgreSQL storage")
    context = _context(item)
    params = ActionSchemaIntentResolver.resolve_params_type(action)
    result = ActionSchemaIntentResolver.resolve_result_type(action)
    expected = OPERATIONS.get(operation, (InspectParams, InspectResult) if inspect else (IntakeParams, IntakeResult))
    if operation != "resource" and item.entry.id != "events":
        raise ValueError("only events may register intake inspection")
    if item.entry.id == "events" and (params, result) != expected:
        raise ValueError("events requires the fixed intake contract")

    async def close(storage: BaseResource) -> None:
        await cast(PostgresStorage, storage).close()

    resource = PerCallConnection(factory=lambda: info.cls(pool=item.pool), finalize=close)

    async def run(request: Any) -> Any:
        if request.__class__ is not params:
            raise ValueError(f"{item.entry.id}: invalid resource parameters")
        caller = context(user=UserInfo(user_id=item.entry.id, roles=()))
        async with connection_scope({info.key: resource}) as connections:
            reply = await machine.run(caller, action(), request, connections)
            if reply.__class__ is not result:
                raise ValueError(f"{item.entry.id}: invalid resource result")
            return reply

    return run


def verify_event_ledger(item: Prepared, *, worker: bool) -> None:
    """Match the approved generation to the migration prefix verified by preflight."""
    scripts = item.candidate.scripts
    supports_periods = within(item.entry.version, OPTIONAL_EVENTS_RANGE)
    has_periods = len(scripts) >= 4 and scripts[3].name == "0004_optional_event_periods.sql"
    if supports_periods != has_periods:
        raise ValueError("events release does not match the optional period migration")
    if not scripts or item.completed + len(item.changes) != len(scripts) or (worker and item.changes):
        raise ValueError("events ledger must match the selected wheel before dispatch")


def _verify_events(plan: Plan, inspectors: list[Callable[[Any], Awaitable[Any]] | None]) -> None:
    for item, inspector in zip(plan.items, inspectors, strict=True):
        if item.entry.id == "events":
            verify_event_ledger(item, worker=False)
            required = {k: v.contract.rights for k, v in plan.registry.items() if "events" in v.contract.consumers}
            requested = {k: frozenset(v) for k, v in item.candidate.passport.sockets.items()}
            if inspector is None or required != requested:
                raise ValueError("incomplete events capabilities")


async def _bind(
    plan: Plan,
    stack: AsyncExitStack,
    machines: EventMachine | None,
    intake: EventIntakeController | None,
) -> None:
    bindings = _load(plan)
    try:
        machine = machines.new_machine() if machines is not None else EventMachine().machine
        dispatch = Dispatch(
            machine,
            plan.target,
            plan.registry,
            (item.candidate.passport for item in plan.items),
            {entry.id: entry.sockets for entry in plan.lock.extensions},
            intake=intake,
        )
        operations = [_operation(item, bind, machine) for item, bind in zip(plan.items, bindings, strict=True)]
        inspectors = [
            _operation(item, bind, machine, inspect=True) for item, bind in zip(plan.items, bindings, strict=True)
        ]
        _verify_events(plan, inspectors)
    except Exception:
        raise ValueError("extension binding declarations or execution graph are invalid") from None
    for item in plan.items:
        await apply_pending(item.storage, item.entry.id, item.entry.version, item.changes, item.completed)
    for item, bind, operation, inspector in zip(plan.items, bindings, operations, inspectors, strict=True):
        try:
            handle = dispatch.connect(
                item.entry.id, settings=item.candidate.settings, resource=operation, inspect=inspector
            )
            binding = await stack.enter_async_context(handle)
            await stack.enter_async_context(bind(binding))
            if item.entry.id == "events":
                rights = item.entry.sockets.get("events-accept", ())
                if intake is None or "accept" not in rights or binding.resource is None:
                    raise ValueError("approved event intake required")
                private = {}
                for name in OPERATIONS:
                    execute = _operation(item, bind, machine, operation=name)
                    if execute is None:
                        raise ValueError("missing private delivery action")
                    private[name] = execute
                stack.enter_context(
                    intake.connected(
                        binding.resource,
                        binding.inspect,
                        binding.sockets["core-reads"],
                        operations=private,
                        target=plan.target,
                        generation=getattr(plan.selection, "generation", ""),
                        recheck=getattr(plan.selection, "recheck", None),
                    )
                )
        except Exception:
            raise ValueError(f"{item.entry.id}: binding failed") from None


async def _start(
    selection: Selection | None,
    host: ExtensionRuntime,
    stack: AsyncExitStack,
    machines: EventMachine | None,
    intake: EventIntakeController | None,
    prepare: Callable[[], Awaitable[None]] | None,
) -> None:
    async with host.guard() as session:
        plan = await preflight(selection, host, session, stack)
        if plan is None:
            return
        if plan.items:
            await _bind(plan, stack, machines, intake)
        try:
            if intake and intake.reads is not None:
                if prepare is None:
                    raise ValueError("missing event startup operation")
                await prepare()
            await host.record(session, plan.lock)
        except Exception:
            raise ValueError("extension activation failed") from None


@asynccontextmanager
async def startup(
    selection: Selection | None,
    host: ExtensionRuntime | None,
    *,
    machines: EventMachine | None = None,
    intake: EventIntakeController | None = None,
    prepare: Callable[[], Awaitable[None]] | None = None,
) -> AsyncIterator[None]:
    """Release the guard before serving. Retire bindings before their private pools."""
    if host is None:
        if selection is not None:
            raise ValueError("configured extension deployment requires core storage")
        if intake and intake.reads is not None and prepare is not None:
            await prepare()
        yield
        return
    stack = AsyncExitStack()
    try:
        await _start(selection, host, stack, machines, intake, prepare)
        yield
    finally:
        try:
            await stack.aclose()
        except Exception:
            raise ValueError("extension shutdown failed") from None
