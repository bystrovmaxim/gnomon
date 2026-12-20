"""Verify the production socket catalog, binding isolation and expiry."""

from dataclasses import replace
from importlib.metadata import version
from uuid import uuid4

import pytest
from maxitor.core.extension_api.delivery import EndPeriodParams, EndPeriodResult
from maxitor.core.extensions.dispatch import Dispatch
from maxitor.core.extensions.event_intake import EventIntakeController, IntakeUnavailableError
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



@pytest.mark.parametrize("optional", [False, True])
async def test_setup_checks_only_installed_optional_rules_against_the_selected_binding(optional):
    from maxitor.core.extensions.compatibility import installed_conflicts
    from maxitor.core.schemas import CoreSchemas
    from maxitor_plugin_sdk.extensions.lock import Entry

    from tests.test_event_admission import _observer, _registry, writer

    class Session:
        installed = True

        async def fetch(self, sql):
            if "AS declarations" in sql:
                return [_registry(writer(), "source"), _registry(_observer(optional=optional))]
            if not self.installed:
                return []
            return [dict(
                organization_id="org", version_id="version", passport_id="org.test.observer",
                version="0.4.0", extension_key="events", version_range=">=1,<2",
            )]

    entry = Entry("events", "maxitor-extension-events", "1.4.0", "events.whl", "a" * 64, RIGHTS)
    session = Session()
    issues = await installed_conflicts(session, CoreSchemas(), (entry,))
    assert not issues or "optional subscriptions require events" in issues[0], issues
    assert bool(issues) is optional
    assert not await installed_conflicts(session, CoreSchemas(), (replace(entry, version="1.5.0"),))
    session.installed = False
    assert not await installed_conflicts(session, CoreSchemas(), ())


def test_worker_requires_the_period_migration_before_serving_optional_events():
    from types import SimpleNamespace

    from maxitor.core.extensions.activate import verify_event_ledger

    current = SimpleNamespace(id="events", version="1.5.0")
    prefix = tuple(SimpleNamespace(name=f"000{i}_existing.sql") for i in range(1, 4))
    final = SimpleNamespace(name="0004_optional_event_periods.sql")
    item = SimpleNamespace(
        entry=current, candidate=SimpleNamespace(scripts=prefix), completed=3, changes=(),
    )
    with pytest.raises(ValueError, match="period"):
        verify_event_ledger(item, worker=True)
    current.version = "1.4.0"
    verify_event_ledger(item, worker=True)
    item.candidate.scripts += (final,)
    item.changes = (final,)
    with pytest.raises(ValueError, match="period"):
        verify_event_ledger(item, worker=False)
    current.version = "1.5.0"
    verify_event_ledger(item, worker=False)
    with pytest.raises(ValueError, match="ledger"):
        verify_event_ledger(item, worker=True)
    item.completed, item.changes = 4, ()
    verify_event_ledger(item, worker=True)



async def test_revocation_returns_only_confirmed_periods_while_connected():
    intake = EventIntakeController({})
    organization, subscriber = uuid4(), "io.test.reader"
    periods = (uuid4(), uuid4())

    async def acknowledge(request):
        assert request == EndPeriodParams(organization=organization, subscriber=subscriber, periods=periods)
        return EndPeriodResult(resolved=1, periods=periods[:1])

    with intake.connected(acknowledge, operations={"reconcile": acknowledge}):
        assert await intake.revoked(organization, subscriber, periods) == periods[:1]
    with pytest.raises(IntakeUnavailableError):
        await intake.revoked(organization, subscriber, periods)
