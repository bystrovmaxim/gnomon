"""Observe installer competition, interruption and recovery through the production actions."""

import asyncio
from contextlib import AsyncExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from maxitor.core.plugins.storage.wheel_storage import WHEELS_CONNECTION_KEY, WheelStorage

from aoa.action_machine.exceptions.handle_error import HandleError
from tests.removal_registry_claims import (
    completed_worker,
    interrupted_worker,
    lost_worker_claim,
    prepare_workers,
    worker_history,
)


async def check_workers(core, installer, admin, urls, schemas, alpha, beta):
    """Use production discovery and run actions with a fresh installer connection for every competing call."""
    from maxitor.core.plugins.actions.run_plugin_removal_action import RunPluginRemovalAction, RunPluginRemovalParams
    from maxitor.core.plugins.actions.take_up_removals_action import TakeUpRemovalsAction, TakeUpRemovalsParams
    from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import PluginRegistryStorageWrapper
    from maxitor.plugin_installer.installer_context import installer_context
    from maxitor.plugin_installer.loop import run_action
    from maxitor.plugin_installer.settings import InstallerSettings

    from aoa.action_machine.graph.node_graph_coordinator_factory import create_node_graph_coordinator
    from aoa.action_machine.logging.log_coordinator import LogCoordinator
    from aoa.action_machine.resources import PerCallConnection
    from aoa.action_machine.runtime.action_product_machine import ActionProductMachine
    from tests.fakes import KeptLogger

    # Capture typed events without printing installation identifiers to the stand log.
    log = KeptLogger()
    machine = ActionProductMachine(graph_coordinator=create_node_graph_coordinator(), log_coordinator=LogCoordinator(loggers=[log]))
    settings = InstallerSettings(dsn=urls["installer"], schemas=schemas, removal_batch_size=2, removal_pause_ms=15)
    context = installer_context(settings)
    async with AsyncExitStack() as stack:
        store = PluginRegistryStorage(connection_params=settings.dsn, schemas=schemas)
        viewer = PluginRegistryStorage(connection_params=urls["core"], schemas=schemas)
        for connection in (store, viewer):
            await connection.open()
            stack.push_async_callback(connection.close)
        directory = stack.enter_context(TemporaryDirectory())
        wheels = WheelStorage(Path(directory) / "wheels")
        target, peer, tables, requester = await prepare_workers(
            core, installer, store, machine, {REGISTRY: PluginRegistryStorageWrapper(store), WHEELS_CONNECTION_KEY: wheels},
            alpha, beta,
        )
        connections = {
            REGISTRY: PerCallConnection(
                factory=lambda: PluginRegistryStorage(connection_params=settings.dsn, schemas=schemas),
                finalize=lambda registry: registry.close(),
            ),
            WHEELS_CONNECTION_KEY: wheels,
        }

        async def run(item):
            result = await run_action(
                machine, connections, RunPluginRemovalAction(), RunPluginRemovalParams(target=item), context=context,
            )
            return result.outcome

        async def scan(*expected):
            result = await run_action(
                machine, connections, TakeUpRemovalsAction(), TakeUpRemovalsParams(), context=context,
            )
            found = [item for item in result.targets if item.plugin == target.plugin]
            assert len(found) == len(expected) and set(found) == set(expected)

        async def progress(item, amount, *operations):
            async with store.removal_snapshot():
                assert await store.count_removal_rows(item.organization, tables) == amount
            history = await worker_history(core, item)
            assert [row["operation"] for row in history] == ["RemovePluginAction", *operations]

        await lost_worker_claim(store, settings.dsn, schemas, target, peer, tables[1])
        await scan(target, peer)
        await scan(target, peer)
        await progress(target, 14)
        await progress(peer, 14)
        async with interrupted_worker(admin, installer, target, run, "pickup"):
            async with asyncio.timeout(3):
                assert await run(target) == "busy"
                await scan(target, peer)
            async with asyncio.timeout(12):
                assert await run(peer) == "removed"
            await progress(target, 14)
            await progress(peer, 0, "RemovalPickup", "CompletePluginRemovalAction")
            completed = await completed_worker(core, viewer, peer, requester, 0)
            assert log.events() == ["PluginRemovedEvent"]
            assert log.lines[0][1].installation_id == str(peer.installation)
            assert log.lines[0][1].occurred_at == completed[-1]["valid_from_at"].isoformat()
        await scan(target)
        await progress(target, 14)
        print("First pickup rolled back, Beta completed during Alpha contention")

        # A child and the first two revisions committed. The fourth revision pins the next batch.
        async with interrupted_worker(admin, installer, target, run, "batch"):
            await progress(target, 11, "RemovalPickup")
            async with asyncio.timeout(3):
                assert await run(target) == "busy"
                await scan(target)
        await progress(target, 11, "RemovalPickup")
        assert log.events() == ["PluginRemovedEvent"]
        print("Lost installer retained 11 of 14 records after two committed batches")

        async with interrupted_worker(admin, installer, target, run, "completion"):
            await progress(target, 0, "RemovalPickup", "RemovalTakeover")
            async with asyncio.timeout(3):
                assert await run(target) == "busy"
                await scan(target)
        await progress(target, 0, "RemovalPickup", "RemovalTakeover")
        await scan(target)
        assert log.events() == ["PluginRemovedEvent", "PluginRemovalResumedEvent"]
        # Even with no rows left, a changed prior deployment must not authorize completion.
        await installer.execute("CREATE INDEX fixture_layout_change ON notes_0_4_0.note(body)")
        try:
            with pytest.raises((ValueError, HandleError)):
                await run(target)
            await progress(target, 0, "RemovalPickup", "RemovalTakeover")
        finally:
            await installer.execute("DROP INDEX notes_0_4_0.fixture_layout_change")
        # Re-read physical presence even after a previous worker observed zero.
        await installer.execute(
            """INSERT INTO notes_0_4_0.note(organization_id,id,body,created_at)
               VALUES($1,gen_random_uuid(),'late fixture',now())""", alpha,
        )
        assert await run(target) == "removed"
        await progress(target, 0, "RemovalPickup", "RemovalTakeover", "RemovalTakeover", "CompletePluginRemovalAction")
        terminal = await completed_worker(core, viewer, target, requester, 2)
        await scan()
        assert await run(target) == "stale"
        # A delayed candidate cannot select the fresh row or erase its same-key object.
        await core.execute(
            """INSERT INTO organization_plugin(organization_id,id,plugin_id,plugin_version_id,state,installed_by,created_at)
               SELECT organization_id,gen_random_uuid(),plugin_id,plugin_version_id,'enabled',installed_by,now()
               FROM organization_plugin WHERE organization_id=$1 AND id=$2""", alpha, target.installation,
        )
        await installer.execute(
            """INSERT INTO notes_0_4_1.note(organization_id,id,body,created_at)
               VALUES($1,md5('1')::uuid,'replacement',now())""", alpha,
        )
        assert await run(target) == "stale"
        await scan()
        assert await worker_history(core, target) == terminal
        assert await installer.fetchval(
            "SELECT count(*) FROM notes_0_4_1.note WHERE organization_id=$1 AND body='replacement'", alpha,
        ) == 1
        assert log.events() == [
            "PluginRemovedEvent", "PluginRemovalResumedEvent", "PluginRemovalResumedEvent", "PluginRemovedEvent",
        ]
        for (_, event), row in zip(log.lines[1:], terminal[2:], strict=True):
            assert event.organization_id == str(alpha) and event.installation_id == str(target.installation)
            assert event.occurred_at == row["valid_from_at"].isoformat()
        print("Interrupted finalization recovered, one completion and no stale replay")
