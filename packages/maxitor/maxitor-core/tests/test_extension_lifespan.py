# packages/maxitor/maxitor-core/tests/test_extension_lifespan.py
"""Real FastAPI lifespan with explicit resources, pinned wheels and a recording activation store."""

import asyncio
import sys
from contextlib import asynccontextmanager

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from maxitor.core.extensions.selection import Selection
from maxitor.core.plugins.plugin_tokens import PLUGIN_TOKENS_CONNECTION_KEY, PluginTokensController
from maxitor.core.server import create_app
from maxitor.core.settings import CoreSettings

from tests.extension_host.contracts import PAIR
from tests.extension_host.deployment import SOURCE, Deployment, RecordingRuntime
from tests.fake_storage import MemoryCoreStorage
from tests.plugin_fakes import MemoryPluginsStorage
from tests.recording_database import recording_pool


def app(deployment, runtime):
    core = MemoryCoreStorage()
    return create_app(
        CoreSettings(session_secret="test", selection=Selection.pin(deployment.link) if deployment else None),
        resources={
            "core": core,
            "plugins": MemoryPluginsStorage(core),
            PLUGIN_TOKENS_CONNECTION_KEY: PluginTokensController(Ed25519PrivateKey.generate()),
        },
        extensions=runtime,
    )


@pytest.fixture
def deployment(tmp_path, monkeypatch):
    release = Deployment(tmp_path)
    monkeypatch.syspath_prepend(str(release.site))
    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    yield release
    for name in list(sys.modules):
        if name.startswith("startup_probe"):
            del sys.modules[name]


@asynccontextmanager
async def enter(application):
    async with application.router.lifespan_context(application):
        yield


async def test_clean_boot_and_lost_deployment_both_read_inventory(deployment):
    host = RecordingRuntime()
    async with enter(app(None, host)):
        assert not host.mutex.locked()
    deployment.add()
    async with enter(app(deployment, host)):
        assert host.stored == [deployment.lock]
    with pytest.raises(ValueError, match="probe"):
        async with enter(app(None, host)):
            pytest.fail("lost deployment reached readiness")


async def test_all_imports_before_migrations_and_all_bindings_before_record(deployment, monkeypatch):
    host = RecordingRuntime(*PAIR)
    deployment.add("probe_peer")
    deployment.add(
        source=SOURCE.replace(
            b"    note('enter')",
            b"""    assert binding.settings['MAXITOR_PROBE_LABEL']=='probe'
    assert binding.settings['MAXITOR_PROBE_KEY'].get_secret_value()=='never-echo-this'
    version = await binding.sockets['probe-read'].read_version()
    assert version.version
    note('enter')""",
        )
    )
    application = app(deployment, host)
    original = host.db["probe"].apply

    async def migrate(*args):
        assert deployment.calls() == ["import:startup_probe", "import:startup_probe_peer"]
        return await original(*args)

    monkeypatch.setattr(host.db["probe"], "apply", migrate)
    routes = tuple(route.path for route in application.routes)
    async with enter(application):
        assert not host.mutex.locked() and host.stored == [deployment.lock]
        assert deployment.calls()[-2:] == ["enter:startup_probe", "enter:startup_probe_peer"]
        assert not any(e.startswith("close:") for e in host.events)
        assert tuple(route.path for route in application.routes) == routes
    assert deployment.calls()[-2:] == ["exit:startup_probe_peer", "exit:startup_probe"]
    assert host.events[-2:] == ["close:probe_peer", "close:probe"]


@pytest.mark.parametrize("fault", ["import", "migration", "binding", "activation"])
async def test_failure_never_yields_and_unwinds(deployment, fault):
    host = RecordingRuntime(*PAIR)
    host.fault = fault
    deployment.add()
    source = SOURCE
    if fault == "import":
        source += b"raise RuntimeError('never-echo-this')\n"
    if fault == "binding":
        source = source.replace(b"    note('enter')", b"    raise RuntimeError('never-echo-this')")
    deployment.add("probe_peer", source=source)
    with pytest.raises(ValueError, match=fault) as refusal:
        async with enter(app(deployment, host)):
            pytest.fail("failed startup reached readiness")
    assert "never-echo-this" not in str(refusal.value) and not host.stored
    assert not host.mutex.locked()
    assert [event for event in host.events if event.startswith("close:")] == ["close:probe_peer", "close:probe"]
    if fault == "import":
        assert not any(db.rows for db in host.db.values())
    if fault in {"import", "migration"}:
        assert not any(event.startswith("enter:") for event in deployment.calls())
    if fault == "binding":
        assert deployment.calls()[-1] == "exit:startup_probe"
    if fault == "activation":
        assert deployment.calls()[-2:] == ["exit:startup_probe_peer", "exit:startup_probe"]


async def test_last_invalid_file_prevents_first_import(deployment):
    host = RecordingRuntime(*PAIR)
    deployment.add()
    root = deployment.add("probe_peer")
    (root / "probe_peer.env").unlink()
    with pytest.raises(ValueError, match="probe_peer"):
        async with enter(app(deployment, host)):
            pytest.fail("invalid selection reached readiness")
    assert deployment.calls() == [] and not any(db.rows for db in host.db.values())


async def test_shadowed_last_module_stops_the_first_import(deployment, monkeypatch, tmp_path):
    deployment.add()
    deployment.add("probe_peer")
    foreign = tmp_path / "foreign"
    foreign.mkdir()
    (foreign / "startup_probe_peer.py").write_text("raise AssertionError('loaded the wrong source')\n")
    monkeypatch.syspath_prepend(str(foreign))
    with pytest.raises(ValueError, match=r"probe_peer.*origin"):
        async with enter(app(deployment, RecordingRuntime(*PAIR))):
            pytest.fail("shadowed package reached readiness")
    assert deployment.calls() == []


async def test_cancelled_activation_closes_every_binding_and_releases_guard(deployment, monkeypatch):
    deployment.add()
    deployment.add("probe_peer")
    host = RecordingRuntime(*PAIR)
    entered = asyncio.Event()

    async def record(*args):
        entered.set()
        await asyncio.Future()

    monkeypatch.setattr(host, "record", record)

    async def start():
        async with enter(app(deployment, host)):
            pytest.fail("cancelled start reached readiness")

    task = asyncio.create_task(start())
    await asyncio.wait_for(entered.wait(), 5)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert not host.mutex.locked()
    assert deployment.calls()[-2:] == ["exit:startup_probe_peer", "exit:startup_probe"]
    assert host.events[-2:] == ["close:probe_peer", "close:probe"]


async def test_prepared_generation_changes_while_waiting(deployment):
    deployment.add()
    host = RecordingRuntime()
    application = app(deployment, host)

    async def start():
        async with enter(application):
            pytest.fail("stale selection reached readiness")

    async with host.mutex:
        task = asyncio.create_task(start())
        await asyncio.sleep(0)
        Deployment(deployment.link.parent, "b" * 32)
    with pytest.raises(ValueError, match="changed"):
        await task
    assert not deployment.calls()


async def test_two_applications_serialize_activation_and_keep_bindings_local(deployment):
    deployment.add()
    host = RecordingRuntime()
    first, second = app(deployment, host), app(deployment, host)
    ready = asyncio.Barrier(2)

    async def start(application):
        async with enter(application):
            await ready.wait()

    await asyncio.wait_for(asyncio.gather(start(first), start(second)), 10)
    assert host.events.count("migrate:probe") == 1
    assert len(host.stored) == 2 and host.events.count("released") == 2
    assert deployment.calls().count("enter:startup_probe") == deployment.calls().count("exit:startup_probe") == 2


RESOURCE = b"""
from contextlib import asynccontextmanager
from pydantic import Field, SecretStr
from maxitor.core.extension_api import resource_action
from aoa.action_machine.domain import BaseDomain
from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import GuestRole, check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.entities import entities
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.resources.postgres import PostgresStorage
from aoa.action_machine.runtime.tools_box import ToolsBox

class StartupDomain(BaseDomain):
    name = "test_startup"
    description = "The private test operation"
    events = ()

@meta(description="The private connection for the installed fixture")
@entities()
class StartupStorage(PostgresStorage):
    async def record(self, label: str) -> None:
        await self._execute("SELECT $1::text", (label,))

class StartupParams(BaseParams):
    pass

class StartupResult(BaseResult):
    ok: bool = Field(description="The private operation completed")

@meta(description="Exercise the extension's declared setting and private connection",domain=StartupDomain)
@check_roles(GuestRole)
@connection(StartupStorage, key="private", description="This extension's own database")
class StartupAction(BaseAction[StartupParams, StartupResult]):
    @summary_aspect("Record the configured label")
    @context_requires("env.MAXITOR_PROBE_LABEL", "env.MAXITOR_PROBE_KEY")
    async def record_summary(self, params: StartupParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView) -> StartupResult:
        assert isinstance(ctx.get("env.MAXITOR_PROBE_KEY"), SecretStr)
        await connections["private"].record(ctx.get("env.MAXITOR_PROBE_LABEL"))
        return StartupResult(ok=True)

@resource_action(StartupAction)
@asynccontextmanager
async def bind(binding):
    result=await binding.resource(StartupParams())
    assert result.ok
    yield
"""


async def test_resource_uses_the_extension_pool_and_declared_providers(deployment, monkeypatch):
    deployment.add(source=RESOURCE)
    host = RecordingRuntime()
    pool, db = recording_pool(lambda query, args: None)

    @asynccontextmanager
    async def database(identity, password):
        yield host.db[identity], pool

    monkeypatch.setattr(host, "database", database)
    async with enter(app(deployment, host)):
        assert db.statements == [("SELECT $1::text", ("probe",))]


async def test_committed_file_survives_a_failed_activation(deployment):
    deployment.add()
    host = RecordingRuntime()
    host.fault = "activation"
    with pytest.raises(ValueError, match="activation"):
        async with enter(app(deployment, host)):
            pytest.fail("unexpected readiness")
    host.fault = None
    async with enter(app(deployment, host)):
        assert host.events.count("migrate:probe") == 1
        assert host.stored == [deployment.lock]



async def test_idle_lifespan_retries_uncertain_losses_and_stops_before_teardown(monkeypatch):
    from maxitor.core.extensions.event_intake import INTAKE, EventIntakeController
    from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage

    pool, _ = recording_pool(lambda *_: [])
    registry = PluginRegistryStorage(pool=pool)
    core = MemoryCoreStorage()
    intake = EventIntakeController({})
    resumed, stopped = asyncio.Event(), asyncio.Event()
    attempts = []

    async def pending(self):
        assert intake.delivery_active
        attempts.append(asyncio.current_task())
        if len(attempts) == 1:
            raise TimeoutError("registry unavailable")
        resumed.set()
        try:
            await asyncio.Event().wait()
        finally:
            stopped.set()

    monkeypatch.setattr(PluginRegistryStorage, "unsettled_event_losses", pending)
    application = create_app(
        CoreSettings(session_secret="test"),
        resources={
            "core": core, "plugins": MemoryPluginsStorage(core),
            PLUGIN_TOKENS_CONNECTION_KEY: PluginTokensController(Ed25519PrivateKey.generate()),
            REGISTRY: registry, INTAKE: intake,
        },
    )
    with intake.connected(None, operations={"reconcile": None}):
        async with enter(application):
            await asyncio.wait_for(resumed.wait(), timeout=7)
            assert len(attempts) == 2 and attempts[0] is attempts[1]
        assert stopped.is_set() and attempts[1].done()
