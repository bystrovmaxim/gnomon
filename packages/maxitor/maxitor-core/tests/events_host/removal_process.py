"""Private child of the disposable stand. Inject timing faults around real installer transactions."""

import asyncio
import json
import os
import sys
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import urlsplit


async def run(config):
    from maxitor.core.plugins.actions.deploy_and_install_action import DeployAndInstallAction
    from maxitor.core.plugins.actions.run_plugin_removal_action import RunPluginRemovalAction
    from maxitor.core.plugins.actions.take_up_removals_action import TakeUpRemovalsAction
    from maxitor.core.plugins.storage.plugin_registry_storage import PluginRegistryStorage
    from maxitor.plugin_installer import loop, process
    from maxitor.plugin_installer.settings import InstallerSettings

    folder = Path.cwd()
    if folder.stat().st_uid != os.getuid() or folder.stat().st_mode & 0o077:
        raise PermissionError("Expected the private installation directory")
    endpoint = urlsplit(config["dsn"])
    if (endpoint.hostname, endpoint.username, endpoint.path) != ("127.0.0.1", "maxitor_installer", "/postgres"):
        raise ValueError("An isolated installer connection is required")
    name = config["name"]
    assert name in {"primary", "competing"}
    settings = InstallerSettings(
        dsn=config["dsn"], wheel_store=folder / "store", runtime=folder / "runtime", builds=folder / "builds",
        removal_socket=folder / (name + ".sock"), extensions_dir=folder / "runtime/current", period_seconds=0.5,
    )
    execute = loop.run_action
    transaction = PluginRegistryStorage.claim_transaction
    delete = PluginRegistryStorage.delete_removal_rows
    count = PluginRegistryStorage.count_removal_rows

    def record(event, **details):
        with (folder / (name + ".jsonl")).open("a") as out:
            out.write(json.dumps(dict(event=event, at=datetime.now(UTC).isoformat(), **details)) + "\n")

    async def hold(point):
        signal = folder / (point + ".arm")
        if name == "primary" and signal.exists():
            signal.rename(folder / (point + ".reached"))
            async with asyncio.timeout(180):
                while (folder / (point + ".reached")).exists():
                    await asyncio.sleep(0.025)

    async def invoke(machine, connections, action, params, **kwargs):
        if isinstance(action, DeployAndInstallAction):
            await hold("before_install")
        try:
            result = await execute(machine, connections, action, params, **kwargs)
        except Exception as error:
            record("interrupted", action=type(action).__name__, reason=type(error).__name__)
            raise
        if isinstance(action, TakeUpRemovalsAction):
            record("discovery", eligible=len(result.targets))
        if isinstance(action, RunPluginRemovalAction):
            record("claim", outcome=result.outcome)
        return result

    @asynccontextmanager
    async def boundaries(store):
        number = getattr(store, "_fixture_commits", 0)
        store._fixture_batch = None
        async with transaction(store):
            yield
        store._fixture_commits = number + 1
        assert not store._require_connection().is_in_transaction()
        if number == 0:
            record("pickup")
            await hold("before_batch")
        elif store._fixture_batch:
            record("batch", **store._fixture_batch)
            await hold("after_batch")
        else:
            await hold("before_finish")

    async def deleting(store, organization, table, limit):
        rows = await delete(store, organization, table, limit)
        store._fixture_batch = {"table": table.id, "rows": rows, "limit": limit}
        await hold("within_batch")
        return rows

    async def counting(store, organization, tables):
        if (folder / "count.offline").exists():
            raise ValueError("Interrupted count")
        return await count(store, organization, tables)

    async def wait(seconds):
        if seconds <= settings.period_seconds:
            await asyncio.sleep(seconds)
            return
        signal = folder / (name + ".scan")
        until = asyncio.get_running_loop().time() + seconds
        while not signal.exists() and asyncio.get_running_loop().time() < until:
            await asyncio.sleep(0.05)
        signal.unlink(missing_ok=True)

    clock = SimpleNamespace(sleep=wait, TaskGroup=asyncio.TaskGroup, Queue=asyncio.Queue, timeout=asyncio.timeout)
    with (
        patch.object(loop, "run_action", invoke),
        patch.object(loop, "asyncio", clock),
        patch.object(PluginRegistryStorage, "claim_transaction", boundaries),
        patch.object(PluginRegistryStorage, "delete_removal_rows", deleting),
        patch.object(PluginRegistryStorage, "count_removal_rows", counting),
    ):
        await process.run(settings)


if __name__ == "__main__":
    asyncio.run(run(json.load(sys.stdin)))
