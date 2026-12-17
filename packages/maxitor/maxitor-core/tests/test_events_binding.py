"""Verify the production socket catalog, binding isolation and expiry."""

from dataclasses import replace
from importlib.metadata import version
from uuid import uuid4

import pytest
from maxitor.core.extensions.dispatch import Dispatch
from maxitor.core.extensions.registered_socket import registered_sockets
from maxitor_plugin_sdk.core_target import select_core
from maxitor_plugin_sdk.events.machine import EventMachine
from maxitor_plugin_sdk.extensions.passport import Passport

RIGHTS = {
    "events-accept": ("accept", "inspect", "skip", "report"),
    "core-reads": ("version-events", "enabled-plugins"),
    "worker": ("deliver",),
}


def extension():
    return Passport("events", "1.2.0", ">=4.23,<5", "migrations", {}, RIGHTS)


def host(release, grants, *extra):
    return Dispatch(
        EventMachine().machine,
        select_core(version("maxitor")),
        registered_sockets(),
        [release, *extra],
        {"events": grants},
    )


def test_exact_permissions_and_one_owner():
    assert set(registered_sockets()) == set(RIGHTS)
    for name, rights in RIGHTS.items():
        socket = registered_sockets()[name].contract
        assert socket.consumers == {"events"} and socket.capacity == 1 and socket.rights == set(rights)
    release = extension()
    for grants in ({}, {**RIGHTS, "worker": ()}, {**RIGHTS, "core-reads": ("enabled-plugins", "unknown")}):
        with pytest.raises(ValueError):
            host(release, grants)
    with pytest.raises(ValueError):
        host(replace(release, id="foreign"), RIGHTS)
    with pytest.raises(ValueError):
        host(release, RIGHTS, release)


async def test_no_recipient_override_no_unguarded_read_and_no_handle_reuse():
    from maxitor.core.extension_api.events import EnabledParams
    from pydantic import ValidationError

    dispatch = host(extension(), RIGHTS)
    org = uuid4()
    with pytest.raises(ValidationError):
        EnabledParams(organization=org, writer="core", recipients=["someone"])
    async with dispatch.connect("events") as binding:
        read = binding.sockets["core-reads"].enabled_plugins
        with pytest.raises(PermissionError):
            await read(EnabledParams(organization=org, writer="core"))
        with pytest.raises(PermissionError):
            async with dispatch.connect("events"):
                pytest.fail("duplicate connection")
    async with dispatch.connect("events"):
        with pytest.raises(PermissionError, match="stale_handle"):
            await read(EnabledParams(organization=org, writer="core"))


async def test_a_pending_private_read_cannot_outlive_the_approved_binding(monkeypatch):
    import asyncio

    from maxitor.core.extension_api.events import EnabledParams, EnabledResult
    from maxitor.core.extensions.event_read_scope import approved_reads

    dispatch = host(extension(), RIGHTS)
    org = uuid4()
    entered, resume = asyncio.Event(), asyncio.Event()
    original = dispatch._machine.run

    async def suspended(context, action, params, *args):
        if isinstance(params, EnabledParams):
            entered.set()
            await resume.wait()
            return EnabledResult(organization=org, address="atlas", source=None, candidates=(), journal=None)
        return await original(context, action, params, *args)

    monkeypatch.setattr(dispatch._machine, "run", suspended)
    with approved_reads(object(), org, "core", version("maxitor")):
        async with dispatch.connect("events") as binding:
            read = binding.sockets["core-reads"].enabled_plugins
            pending = asyncio.create_task(read(EnabledParams(organization=org, writer="core")))
            await asyncio.wait_for(entered.wait(), 2)
        resume.set()
        with pytest.raises(PermissionError, match="stale_handle"):
            await pending
