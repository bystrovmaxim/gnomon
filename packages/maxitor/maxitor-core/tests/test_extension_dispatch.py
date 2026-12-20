# packages/maxitor/maxitor-core/tests/test_extension_dispatch.py
"""Run the actual AOA parent and child, including checks at the lifetime and result boundaries."""

import asyncio
from dataclasses import FrozenInstanceError, asdict
from typing import Any

import pytest
from maxitor.core.extension_api import Version
from maxitor.core.extensions.core_extension_role import CoreExtensionRole
from maxitor.core.extensions.extension_refused_event import ExtensionRefusedEvent
from pydantic import SecretStr

from aoa.action_machine.context.context import Context
from aoa.action_machine.exceptions.access_denied import AccessDenied
from aoa.action_machine.model import BaseParams
from aoa.action_machine.runtime.action_product_machine import ActionProductMachine
from tests.extension_host.contracts import SOCKET, VERSION, claim
from tests.extension_host.dispatch_version_action import DispatchVersionAction
from tests.extension_host.private_read_action import PrivateReadAction, ReadParams, VersionResult
from tests.extension_host.runtime import host, machine
from tests.fakes import KeptLogger


@pytest.fixture
def logger() -> KeptLogger:
    return KeptLogger()


@pytest.fixture
def runtime(logger: KeptLogger) -> ActionProductMachine:
    return machine(logger)


async def test_fixed_read_uses_fresh_context_and_nested_action(
    runtime: ActionProductMachine, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[Context, object, BaseParams]] = []
    execute = runtime.run

    async def record(context: Context, action: Any, params: Any, *args: Any, **kwargs: Any) -> Any:
        calls.append((context, action, params))
        return await execute(context, action, params, *args, **kwargs)

    monkeypatch.setattr(runtime, "run", record)
    async with host(runtime).connect("probe") as binding:
        read = binding.sockets[SOCKET].read_version
        first = await read()
        assert isinstance(first, Version) and asdict(first) == {"version": VERSION}
        assert await read() == first
        with pytest.raises(FrozenInstanceError):
            first.version = "other"  # type: ignore[misc]
        for field in ("box", "action", "state", "params", "context", "credentials", "run"):
            assert not hasattr(binding, field) and not hasattr(binding.sockets[SOCKET], field)
    assert len(calls) == 2
    for context, action, params in calls:
        assert context.user.roles == (CoreExtensionRole,)
        assert context.user.user_id == "probe" and context.user.session_id is None
        assert isinstance(action, DispatchVersionAction) and params.model_dump() == {}
    assert all(left is not right for left, right in zip(calls[0], calls[1], strict=True))


async def test_caller_cannot_add_arguments_or_select_an_action(
    runtime: ActionProductMachine, logger: KeptLogger
) -> None:
    async with host(runtime).connect("probe") as binding:
        read: Any = binding.sockets[SOCKET].read_version
        with pytest.raises(PermissionError, match="invalid_arguments"):
            await read("sensitive-input")
        with pytest.raises(PermissionError, match="invalid_arguments"):
            await read(action=PrivateReadAction, identity="someone")
    denials = [event for _, event in logger.lines if isinstance(event, ExtensionRefusedEvent)]
    assert len(denials) == 2
    assert all(
        (e.stage, e.socket, e.extension_id, e.reason) == ("dispatch", SOCKET, "probe", "invalid_arguments")
        for e in denials
    )
    assert "sensitive-input" not in repr(logger.lines) and "someone" not in repr(logger.lines)


@pytest.mark.parametrize(
    "answer",
    [
        None,
        {"version": VERSION},
        VersionResult.model_construct(),
        VersionResult.model_construct(version=5),
        VersionResult.model_construct(version=" "),
        VersionResult.model_construct(version=VERSION).model_copy(update={"token": "private"}),
    ],
)
async def test_bad_result_never_crosses_the_boundary(
    runtime: ActionProductMachine, monkeypatch: pytest.MonkeyPatch, logger: KeptLogger, answer: object
) -> None:
    execute = runtime.run

    async def bad_result(context: Context, action: Any, params: Any) -> Any:
        if isinstance(action, DispatchVersionAction):
            return answer
        return await execute(context, action, params)

    monkeypatch.setattr(runtime, "run", bad_result)
    async with host(runtime).connect("probe") as binding:
        with pytest.raises(PermissionError, match="invalid_result"):
            await binding.sockets[SOCKET].read_version()
    assert "ExtensionRefusedEvent" in logger.events() and "private" not in repr(logger.lines)


async def test_child_checks_the_internal_role_itself(runtime: ActionProductMachine) -> None:
    with pytest.raises(AccessDenied):
        await runtime.run(Context(), PrivateReadAction(), ReadParams())


async def test_sharing_never_unions_permissions(runtime: ActionProductMachine) -> None:
    app = host(runtime, claim(), claim("probe_peer", ()))
    async with app.connect("probe") as primary, app.connect("probe_peer") as peer:
        values = await asyncio.gather(
            primary.sockets[SOCKET].read_version(), peer.sockets[SOCKET].read_version(), return_exceptions=True
        )
        assert values[0] == Version(VERSION)
        assert isinstance(values[1], PermissionError) and "permission_denied" in str(values[1])
        with pytest.raises(TypeError):
            peer.sockets[SOCKET] = primary.sockets[SOCKET]  # type: ignore[index]


async def test_expired_handles_never_revive_or_cross_applications(runtime: ActionProductMachine) -> None:
    first = host(runtime)
    other = host(machine(KeptLogger()))
    async with first.connect("probe") as original:
        old = original.sockets[SOCKET].read_version
        with pytest.raises(PermissionError, match="already_connected"):
            async with first.connect("probe"):
                pytest.fail("duplicate binding")
    async with other.connect("probe") as live, first.connect("probe") as replacement:
        with pytest.raises(PermissionError, match="stale_handle"):
            await old()
        assert await live.sockets[SOCKET].read_version() == await replacement.sockets[SOCKET].read_version()
    with pytest.raises(PermissionError, match="unknown_identity"):
        async with first.connect("outsider"):
            pytest.fail("unlisted identity")


async def test_settings_and_resource_are_scoped_to_the_binding(runtime: ActionProductMachine) -> None:
    app = host(runtime, claim(settings={"LABEL": False, "KEY": True}), claim("probe_peer", ()))
    values = {"LABEL": "only probe", "KEY": "test-private-value"}

    async def access(value: str) -> str:
        return value.upper()

    async with app.connect("probe", settings=values, resource=access) as binding, app.connect("probe_peer") as peer:
        values["LABEL"] = "changed"
        assert binding.settings["LABEL"] == "only probe" and not peer.settings
        assert isinstance(binding.settings["KEY"], SecretStr)
        assert "test-private-value" not in repr(binding)
        with pytest.raises(TypeError):
            binding.settings["KEY"] = "other"  # type: ignore[index]
        private = binding.resource
        assert private is not None and await private("sample") == "SAMPLE"
        assert peer.resource is None
    with pytest.raises(PermissionError, match="stale_handle"):
        await private("late")
    for incorrect in ({"LABEL": "missing"}, {**values, "OTHER": "undeclared"}):
        with pytest.raises(ValueError, match="settings"):
            async with app.connect("probe", settings=incorrect):
                pytest.fail("wrong settings")


async def test_a_result_in_flight_cannot_reach_a_reopened_connection(
    runtime: ActionProductMachine, monkeypatch: pytest.MonkeyPatch
) -> None:
    started, finish = asyncio.Event(), asyncio.Event()
    execute = runtime.run

    async def delayed(context: Context, action: Any, params: Any) -> Any:
        if isinstance(action, DispatchVersionAction):
            started.set()
            await finish.wait()
        return await execute(context, action, params)

    monkeypatch.setattr(runtime, "run", delayed)
    app = host(runtime)
    async with app.connect("probe") as first:
        pending = asyncio.ensure_future(first.sockets[SOCKET].read_version())
        await asyncio.wait_for(started.wait(), timeout=5)
    async with app.connect("probe") as second:
        finish.set()
        with pytest.raises(PermissionError, match="stale_handle"):
            await pending
        assert await second.sockets[SOCKET].read_version() == Version(VERSION)


async def test_failure_does_not_publish_action_details(
    runtime: ActionProductMachine, logger: KeptLogger, monkeypatch: pytest.MonkeyPatch
) -> None:
    execute = runtime.run

    async def broken(context: Context, action: Any, params: Any) -> Any:
        if isinstance(action, DispatchVersionAction):
            raise RuntimeError("sensitive action details")
        return await execute(context, action, params)

    monkeypatch.setattr(runtime, "run", broken)
    async with host(runtime).connect("probe") as binding:
        with pytest.raises(PermissionError, match="read_failed") as refused:
            await binding.sockets[SOCKET].read_version()
    assert "sensitive action details" not in repr(logger.lines) + str(refused.value)
    assert "ExtensionRefusedEvent" in logger.events()


async def test_version_reads_are_bound_to_one_guarded_event_and_exact_participants(monkeypatch):
    from importlib.metadata import version
    from uuid import uuid4

    from maxitor.core.extension_api.events import EnabledParams, EnabledResult, VersionParams
    from maxitor.core.extensions.dispatch import Dispatch
    from maxitor.core.extensions.event_read_scope import approved_reads
    from maxitor.core.extensions.registered_socket import registered_sockets
    from maxitor_plugin_sdk.core_target import select_core
    from maxitor_plugin_sdk.events.machine import EventMachine
    from maxitor_plugin_sdk.extensions.passport import Passport

    rights = {
        "events-accept": ("accept", "inspect", "skip", "report"),
        "core-reads": ("version-events", "enabled-plugins"),
        "worker": ("deliver",),
    }
    passport = Passport("events", "1.5.0", ">=4.26,<5", "migrations", {}, rights)
    executor = EventMachine().machine
    dispatch = Dispatch(executor, select_core(version("maxitor")), registered_sockets(), [passport], {"events": rights})
    organization = uuid4()
    writer, release = "io.test.publisher", str(uuid4())
    request = VersionParams(owner=writer, writer=writer, release=release, event="Changed", channel="business", level="info")
    execute = executor.run
    async def run(context, action, params, *args, **kwargs):
        if isinstance(params, EnabledParams):
            return EnabledResult(organization=organization, address="here", source=None, candidates=(), journal=None)
        if isinstance(params, VersionParams):
            pytest.fail("a version outside the guarded event reached storage")
        return await execute(context, action, params, *args, **kwargs)

    monkeypatch.setattr(executor, "run", run)
    async with dispatch.connect("events") as binding:
        socket = binding.sockets["core-reads"]
        with approved_reads(object(), organization, writer, release, offer=("Changed", "business", "info")):
            with pytest.raises(PermissionError, match="permission_denied"):
                await socket.enabled_plugins(EnabledParams(organization=uuid4(), writer=writer))
            await socket.enabled_plugins(EnabledParams(organization=organization, writer=writer))
            for change in (
                {"owner": "io.test.foreign"}, {"release": str(uuid4())}, {"event": "Another"},
                {"level": "warning"}, {"channel": "security"}, {"writer": "core"},
            ):
                with pytest.raises(PermissionError, match="permission_denied"):
                    await socket.version_events(request.model_copy(update=change))
            from contextvars import copy_context
            inherited = copy_context()
        with pytest.raises(PermissionError, match="permission_denied"):
            await asyncio.create_task(socket.version_events(request), context=inherited)
