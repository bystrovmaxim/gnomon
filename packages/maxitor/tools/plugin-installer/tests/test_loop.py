# packages/maxitor/tools/plugin-installer/tests/test_loop.py
"""
The installer's round: the queue first, then each install in calls of its own — its frontend's build, then its
deployment — every call as the installer and with only the connections its action declares; the settings never show
the installer's DSN.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from maxitor.core.plugins.actions.build_frontend_action import BuildFrontendAction, BuildResult
from maxitor.core.plugins.actions.check_version_action import CheckResult, CheckVersionAction
from maxitor.core.plugins.actions.deploy_and_install_action import DeployAndInstallAction, DeployResult
from maxitor.core.plugins.actions.move_frontend_generation_action import MoveFrontendGenerationAction, MoveResult
from maxitor.core.plugins.actions.take_up_pending_action import PendingInstallSchema, TakeUpPendingAction, TakeUpResult
from maxitor.core.plugins.frontend_builder import FrontendBuilderController
from maxitor.core.plugins.gateways.wheel_source_gateway import WheelSourceGateway
from maxitor.core.plugins.installer_role import InstallerRole
from maxitor.core.plugins.storage.deploy_storage import DeployStorage
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from maxitor.core.plugins.storage.plugin_runtime_storage import PluginRuntimeStorage
from maxitor.core.plugins.storage.wheel_storage import WheelStorage
from maxitor.plugin_installer.loop import INSTALLER, declared, one_round
from maxitor.plugin_installer.settings import InstallerSettings


class Machine:
    """A machine that records what it is asked to run and answers from a script."""

    def __init__(self, to_build: list[str] | None = None) -> None:
        self.runs: list[tuple[Any, Any, Any, set[str]]] = []
        self.to_build = to_build or []

    async def run(self, context: Any, action: Any, params: Any, connections: Any) -> Any:
        self.runs.append((context, action, params, set(connections or {})))
        if isinstance(action, TakeUpPendingAction):
            return TakeUpResult(
                versions=["v1"],
                installs=[
                    PendingInstallSchema(organization_id="o1", row_id="r1", version_id="v1"),
                    PendingInstallSchema(organization_id="o2", row_id="r2", version_id="v2"),
                ],
            )
        if isinstance(action, CheckVersionAction):
            return CheckResult(state="active")
        if isinstance(action, BuildFrontendAction):
            return BuildResult(state="built")
        if isinstance(action, MoveFrontendGenerationAction):
            moves = sum(isinstance(a, MoveFrontendGenerationAction) for _c, a, _p, _k in self.runs)
            return MoveResult(state="waiting", to_build=self.to_build) if moves == 1 else MoveResult(state="moved", to_build=[])
        return DeployResult(state="enabled")


async def test_a_round_takes_up_the_queue_then_each_install(tmp_path: Path) -> None:
    machine = Machine()
    connections = {
        REGISTRY: PluginRegistryStorage(connection_params="postgresql://unused"),
        "deploy": DeployStorage(connection_params="postgresql://unused"),
        "wheels": WheelStorage(tmp_path / "wheels"),
        "runtime": PluginRuntimeStorage(tmp_path / "runtime", "postgresql://u@db/maxitor"),
        "wheel_source": WheelSourceGateway(1024, 1.0),
        "frontend_builder": FrontendBuilderController(tmp_path / "builds", version="9.9.9"),
        "unused": WheelStorage(tmp_path / "unused"),
    }
    assert await one_round(machine, connections, started=True) == 3  # type: ignore[arg-type]
    actions = [type(action) for _ctx, action, _params, _keys in machine.runs]
    assert actions == [
        TakeUpPendingAction, CheckVersionAction, BuildFrontendAction, DeployAndInstallAction, BuildFrontendAction, DeployAndInstallAction,
        MoveFrontendGenerationAction,
    ]
    assert machine.runs[0][2].started is True and machine.runs[1][2].version_id == "v1"
    assert [p.version_id for _c, a, p, _k in machine.runs if isinstance(a, BuildFrontendAction)] == ["v1", "v2"]
    deploys = [(p.organization_id, p.row_id) for _c, a, p, _k in machine.runs if isinstance(a, DeployAndInstallAction)]
    assert deploys == [("o1", "r1"), ("o2", "r2")]
    assert machine.runs[0][3] == {"deploy"} and machine.runs[3][3] == {REGISTRY, "wheels", "runtime"}
    assert machine.runs[2][3] == {"deploy", "wheels", "frontend_builder"}
    assert machine.runs[1][3] == {REGISTRY, "wheels", "wheel_source"}
    assert all(context is INSTALLER for context, *_ in machine.runs)
    assert INSTALLER.user.roles == (InstallerRole,)


async def test_the_upgrade_round_builds_what_the_core_lacks_one_at_a_time_then_moves(tmp_path: Path) -> None:
    from maxitor.plugin_installer.loop import upgrade_round

    machine = Machine(to_build=["v3", "v4"])
    connections = {
        REGISTRY: PluginRegistryStorage(connection_params="postgresql://unused"),
        "deploy": DeployStorage(connection_params="postgresql://unused"),
        "wheels": WheelStorage(tmp_path / "wheels"),
        "frontend_builder": FrontendBuilderController(tmp_path / "builds", version="9.9.9"),
    }
    await upgrade_round(machine, connections)  # type: ignore[arg-type]
    steps = [(type(a).__name__, getattr(p, "version_id", None)) for _c, a, p, _k in machine.runs]
    assert steps == [
        ("MoveFrontendGenerationAction", None),
        ("BuildFrontendAction", "v3"),
        ("BuildFrontendAction", "v4"),
        ("MoveFrontendGenerationAction", None),
    ]
    assert machine.runs[0][3] == {"deploy"}


def test_declared_takes_only_what_an_action_names() -> None:
    assert set(declared(TakeUpPendingAction, {"deploy": 1, "wheels": 2})) == {"deploy"}


def test_the_settings_never_show_the_dsn(monkeypatch: Any) -> None:
    monkeypatch.setenv("MAXITOR_INSTALLER_DSN", "postgresql://maxitor_installer:s3cret@db/maxitor")
    settings = InstallerSettings.from_environment()
    assert "s3cret" not in repr(settings) and settings.period_seconds == 60.0 and settings.wheel_max_bytes == 50 * 1024 * 1024


async def test_an_install_cut_off_by_a_stop_is_finished_by_the_next_start(tmp_path: Path) -> None:
    """The installer dies in the middle of a deploy; started again, it takes the same row up and finishes it."""

    class Dying(Machine):
        async def run(self, context: Any, action: Any, params: Any, connections: Any) -> Any:
            if isinstance(action, DeployAndInstallAction):
                raise SystemExit("the installer's process stops")
            return await super().run(context, action, params, connections)

    connections = {
        REGISTRY: PluginRegistryStorage(connection_params="postgresql://unused"),
        "deploy": DeployStorage(connection_params="postgresql://unused"),
        "wheels": WheelStorage(tmp_path / "wheels"),
        "runtime": PluginRuntimeStorage(tmp_path / "runtime", "postgresql://u@db/maxitor"),
        "wheel_source": WheelSourceGateway(1024, 1.0),
        "frontend_builder": FrontendBuilderController(tmp_path / "builds", version="9.9.9"),
    }
    with pytest.raises(SystemExit):
        await one_round(Dying(), connections, started=True)  # type: ignore[arg-type]
    again = Machine()
    await one_round(again, connections, started=True)  # type: ignore[arg-type]
    finished = [(p.organization_id, p.row_id) for _c, a, p, _k in again.runs if isinstance(a, DeployAndInstallAction)]
    assert finished == [("o1", "r1"), ("o2", "r2")]


async def test_a_refused_connection_is_reported_and_the_next_round_starts_again(tmp_path: Path, monkeypatch: Any) -> None:
    """The database refuses: the round writes the critical event and the loop goes on, still taking up as a start."""
    from maxitor.core.plugins.actions.report_connection_refused_action import ReportConnectionRefusedAction
    from maxitor.plugin_installer import loop

    from aoa.action_machine.exceptions.handle_error import HandleError

    class Refusing(Machine):
        rounds = 0

        async def run(self, context: Any, action: Any, params: Any, connections: Any) -> Any:
            if isinstance(action, TakeUpPendingAction):
                Refusing.rounds += 1
                if Refusing.rounds == 1:
                    raise HandleError("PostgreSQL connection error: password authentication failed")
                self.runs.append((context, action, params, set()))
                raise SystemExit("stop the test")
            self.runs.append((context, action, params, set()))
            return None

    async def no_wait(_seconds: float) -> None:
        return None

    monkeypatch.setattr(asyncio, "sleep", no_wait)
    machine = Refusing()
    with pytest.raises(SystemExit):
        await loop.run_forever(machine, {"deploy": DeployStorage(connection_params="postgresql://unused")}, 60)  # type: ignore[arg-type]
    reported = [p for _c, a, p, _k in machine.runs if isinstance(a, ReportConnectionRefusedAction)]
    assert [p.reason for p in reported] == ["PostgreSQL connection error: password authentication failed"]
    assert machine.runs[-1][2].started is True


class DiscoveryClock:
    """Advance the discovery timer only. Socket I/O and worker cancellations still use the real loop."""

    def __init__(self, monkeypatch: Any) -> None:
        from maxitor.plugin_installer import loop

        self.now = 0.0
        self.delay: asyncio.Queue[float] = asyncio.Queue()
        self.advance = asyncio.Event()
        monkeypatch.setattr(loop, "monotonic", lambda: self.now)
        monkeypatch.setattr(loop, "asyncio", SimpleNamespace(
            sleep=self.sleep, TaskGroup=asyncio.TaskGroup, Queue=asyncio.Queue, timeout=asyncio.timeout,
        ))

    async def sleep(self, seconds: float) -> None:
        self.delay.put_nowait(seconds)
        await self.advance.wait()
        self.advance.clear()
        self.now += seconds


async def test_two_workers_visit_each_pair_once_in_order_while_scans_continue(tmp_path: Path, monkeypatch: Any, caplog: Any) -> None:
    from maxitor.core.plugins.actions.run_plugin_removal_action import RunPluginRemovalAction
    from maxitor.core.plugins.actions.take_up_removals_action import TakeUpRemovalsAction
    from maxitor.core.plugins.removal_target import RemovalTarget
    from maxitor.plugin_installer.loop import run_removals

    clock = DiscoveryClock(monkeypatch)
    plugin = uuid4()
    targets = tuple(RemovalTarget(uuid4(), plugin, uuid4(), uuid4(), "org.sample") for _ in range(6))
    first, second, busy, failed, old, new = targets
    start_second = asyncio.Event()
    finish_second = asyncio.Event()
    drained = asyncio.Event()
    retried = asyncio.Event()
    started: list[RemovalTarget] = []
    scans: list[float] = []
    active = peak = 0

    async def run(context: Any, action: Any, params: Any, connections: Any) -> Any:
        nonlocal active, peak
        if isinstance(action, TakeUpRemovalsAction):
            scans.append(clock.now)
            if len(scans) == 1:
                return SimpleNamespace(targets=(first, first, second, busy, failed, old))
            if len(scans) == 2:
                return SimpleNamespace(targets=(new, *targets))
            return SimpleNamespace(targets=(first, busy, failed))
        target = params.target
        started.append(target)
        active += 1
        peak = max(active, peak)
        try:
            if target == first:
                await asyncio.Event().wait()
            elif target == second:
                start_second.set()
                await finish_second.wait()
            elif target == busy and started.count(busy) == 1:
                return SimpleNamespace(outcome="busy")
            elif target == failed:
                if started.count(failed) == 1:
                    raise ValueError("private deployment details")
                retried.set()
            elif target == new:
                drained.set()
            return SimpleNamespace(outcome="complete")
        finally:
            active -= 1

    machine = AsyncMock()
    machine.run.side_effect = run
    connections = {
        REGISTRY: PluginRegistryStorage(connection_params="postgresql://unused"),
        "wheels": WheelStorage(tmp_path / "wheels"),
        "unused": WheelStorage(tmp_path / "unused"),
    }
    ready = asyncio.Event()
    settings = InstallerSettings(dsn="postgresql://unused", removal_batch_size=17, removal_pause_ms=3)
    task = asyncio.create_task(run_removals(machine, connections, settings, ready))
    try:
        async with asyncio.timeout(3):
            await clock.delay.get()
            await start_second.wait()
            clock.advance.set()
            await clock.delay.get()
            assert ready.is_set() and started == [first, second]
            finish_second.set()
            await drained.wait()
            assert tuple(started) == targets and peak == 2 and active == 1
            clock.advance.set()
            await retried.wait()
            assert tuple(started) == (*targets, busy, failed)
            assert len(scans) == 3 and active == 1 and "private deployment details" not in caplog.text
            for call in machine.run.await_args_list:
                context, action, _, resources = call.args
                assert context.user.roles == (InstallerRole,)
                assert context.resolve("env.removal_batch_size") == 17 and context.resolve("env.removal_pause_ms") == 3
                assert isinstance(action, TakeUpRemovalsAction | RunPluginRemovalAction)
                assert set(resources) == ({REGISTRY} if isinstance(action, TakeUpRemovalsAction) else {REGISTRY, "wheels"})
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    assert not ready.is_set() and not active


async def test_discovery_runs_each_minute_during_a_slow_build_and_clears_readiness_on_outage(monkeypatch: Any, caplog: Any) -> None:
    from maxitor.core.plugins.actions.inspect_removal_scope_action import (
        InspectRemovalScopeAction,
        InspectRemovalScopeParams,
        InspectRemovalScopeResult,
    )
    from maxitor.core.plugins.actions.run_plugin_removal_action import RunPluginRemovalAction
    from maxitor.core.plugins.actions.take_up_removals_action import TakeUpRemovalsAction
    from maxitor.core.plugins.removal_inspection_controller import RemovalInspectionController
    from maxitor.core.plugins.removal_target import RemovalTarget
    from maxitor.core.plugins.verified_removal_release import VerifiedRemovalRelease
    from maxitor.core.schemas import CoreSchemas
    from maxitor.plugin_installer import process

    from aoa.action_machine.exceptions.handle_error import HandleError

    clock = DiscoveryClock(monkeypatch)
    scans: list[float] = []
    building = asyncio.Event()
    working = asyncio.Event()
    claimed: set[RemovalTarget] = set()
    pending = tuple(RemovalTarget(uuid4(), uuid4(), uuid4(), uuid4(), "org.sample") for _ in range(2))
    monkeypatch.setattr(process, "PostgresPool", Mock(return_value=AsyncMock()))
    monkeypatch.setattr(process, "recover_references", AsyncMock(return_value=True))
    for storage in (PluginRegistryStorage, DeployStorage):
        monkeypatch.setattr(storage, "open", AsyncMock())
        monkeypatch.setattr(storage, "close", AsyncMock())
    monkeypatch.setattr(PluginRegistryStorage, "removal_snapshot", Mock(return_value=AsyncMock()))

    async def run(context: Any, action: Any, params: Any, connections: Any) -> Any:
        if isinstance(action, TakeUpPendingAction):
            return TakeUpResult(versions=[], installs=[PendingInstallSchema(organization_id="o", row_id="r", version_id="v")])
        if isinstance(action, BuildFrontendAction):
            building.set()
            await asyncio.Event().wait()
        if isinstance(action, TakeUpRemovalsAction):
            scans.append(clock.now)
            clock.now += 3
            if len(scans) != 2:
                raise HandleError("database unavailable: private connection details")
            return SimpleNamespace(targets=pending)
        if isinstance(action, RunPluginRemovalAction):
            claimed.add(params.target)
            if len(claimed) == 2:
                working.set()
            try:
                await asyncio.Event().wait()
            finally:
                claimed.remove(params.target)
        if isinstance(action, InspectRemovalScopeAction):
            return InspectRemovalScopeResult(
                operation_id=params.operation_id, verified=True, guarded_writes=True,
                releases=(VerifiedRemovalRelease(
                    release=params.release, wheel_digest="a" * 64, layout_digest="b" * 64, managed=True,
                ),),
            )
        raise AssertionError(type(action).__name__)

    machine = AsyncMock()
    machine.run.side_effect = run
    with TemporaryDirectory(dir="/tmp") as directory:
        address = Path(directory) / "inspect.sock"
        settings = InstallerSettings(
            dsn="postgresql://unused", period_seconds=237, removal_socket=address, schemas=CoreSchemas(plugins="private_registry"),
        )
        request = InspectRemovalScopeParams(organization=uuid4(), installation=uuid4(), release=uuid4(), operation_id=uuid4())
        client = RemovalInspectionController(address, timeout=1)
        task = asyncio.create_task(process.run(settings, machine=machine))
        try:
            async with asyncio.timeout(3):
                await building.wait()
                for expected in (False, True, False):
                    assert await clock.delay.get() == 57
                    if expected:
                        await working.wait()
                    result = await client.inspect(request)
                    assert result and result.verified and result.worker_ready is expected
                    clock.advance.set()
                assert scans == [0, 60, 120]
                stores = [
                    call.args[3][REGISTRY] for call in machine.run.await_args_list
                    if isinstance(call.args[1], TakeUpRemovalsAction | RunPluginRemovalAction)
                ]
                assert len(set(stores)) == 5 and claimed == set(pending)
                assert all(store._pool is None and store._removal_dsn == settings.dsn for store in stores)
                assert all(
                    store._connection_params["server_settings"]["search_path"] == settings.schemas.search_path("plugins")
                    for store in stores
                )
                assert "private connection details" not in caplog.text
        finally:
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        assert not address.exists() and not claimed


async def test_startup_outage_retries_normal_checks_without_replaying_an_explicit_restore(monkeypatch: Any) -> None:
    from maxitor.core.plugins.reference_restore import ReferenceRestore
    from maxitor.plugin_installer import process

    from aoa.action_machine.exceptions.handle_error import HandleError

    pool, delay = Mock(return_value=AsyncMock()), AsyncMock()
    start = AsyncMock()
    recover = AsyncMock(side_effect=[HandleError("offline"), True, HandleError("offline"), False])
    monkeypatch.setattr(process, "PostgresPool", pool)
    monkeypatch.setattr(process, "recover_references", recover)
    monkeypatch.setattr(process, "run_forever", start)
    monkeypatch.setattr(process, "run_removals", AsyncMock())
    monkeypatch.setattr(process, "asyncio", SimpleNamespace(sleep=delay, Event=asyncio.Event, TaskGroup=asyncio.TaskGroup))
    settings = InstallerSettings(dsn="postgresql://unused", period_seconds=233)
    await process.run(settings, machine=AsyncMock())
    assert pool.call_args.kwargs["min_size"] == 0 and recover.await_count == 2
    restore = ReferenceRestore(organization=uuid4(), installation=uuid4(), operation=uuid4(), previous=None)
    with pytest.raises(HandleError):
        await process.run(settings, machine=AsyncMock(), restore=restore)
    with pytest.raises(ValueError, match="remains held"):
        await process.run(settings, machine=AsyncMock())
    delay.assert_awaited_once_with(60)
    start.assert_awaited_once()
