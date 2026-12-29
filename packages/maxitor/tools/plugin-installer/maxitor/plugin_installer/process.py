# packages/maxitor/tools/plugin-installer/maxitor/plugin_installer/process.py
"""
The installer's process: its connections, built once from its settings, and its loop.

The installer uses one pool for ordinary work and a dedicated connection for each cleanup claim.
The wheel store and environment files live in their own directories. Frontends build over Docker.
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Any, cast

from maxitor.core.plugins.actions.add_marketplace_version_action import AddMarketplaceVersionAction, AddVersionParams
from maxitor.core.plugins.actions.complete_reference_restore_action import (
    CompleteReferenceRestoreAction,
    CompleteReferenceRestoreParams,
)
from maxitor.core.plugins.actions.prepare_reference_restore_action import (
    PrepareReferenceRestoreAction,
    PrepareReferenceRestoreParams,
)
from maxitor.core.plugins.event_process import core_machine
from maxitor.core.plugins.frontend_builder import BUILDER_CONNECTION_KEY, FrontendBuilderController
from maxitor.core.plugins.gateways.wheel_source_gateway import WHEEL_SOURCE_CONNECTION_KEY, WheelSourceGateway
from maxitor.core.plugins.reference_restore import ReferenceRestore
from maxitor.core.plugins.storage.deploy_storage import DEPLOY_CONNECTION_KEY, DeployStorage
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from maxitor.core.plugins.storage.plugin_runtime_storage import RUNTIME_CONNECTION_KEY, PluginRuntimeStorage
from maxitor.core.plugins.storage.wheel_storage import WHEELS_CONNECTION_KEY, WheelStorage
from maxitor.core.plugins.wheel import read_wheel
from maxitor.plugin_installer.loop import run_action, run_forever, run_removals
from maxitor.plugin_installer.reference_backend import PRIVATE, ReferenceBackend
from maxitor.plugin_installer.removal_inspection import removal_listener
from maxitor.plugin_installer.settings import InstallerSettings
from maxitor_plugin_sdk.references.actions.recover_reference_admission_action import (
    RecoverReferenceAdmissionAction,
    RecoverReferenceAdmissionParams,
)
from packageurl import PackageURL

from aoa.action_machine.exceptions.handle_error import HandleError
from aoa.action_machine.resources import PerCallConnection
from aoa.action_machine.resources.postgres import PostgresPool
from aoa.action_machine.runtime.action_product_machine import ActionProductMachine


def connections_of(settings: InstallerSettings, pool: PostgresPool) -> dict[str, Any]:
    """The installer's connections, declared in place."""
    return {
        REGISTRY: PerCallConnection(
            factory=lambda: PluginRegistryStorage(
                pool=pool, schemas=settings.schemas, selection_link=settings.extensions_dir, removal_dsn=settings.dsn,
            ),
            finalize=lambda storage: cast(PluginRegistryStorage, storage).close(),
        ),
        DEPLOY_CONNECTION_KEY: PerCallConnection(
            factory=lambda: DeployStorage(pool=pool, schemas=settings.schemas, selection_link=settings.extensions_dir),
            finalize=lambda storage: cast(DeployStorage, storage).close(),
        ),
        WHEELS_CONNECTION_KEY: WheelStorage(settings.wheel_store, settings.wheel_max_bytes),
        RUNTIME_CONNECTION_KEY: PluginRuntimeStorage(settings.runtime, settings.dsn),
        WHEEL_SOURCE_CONNECTION_KEY: WheelSourceGateway(settings.wheel_max_bytes, settings.wheel_timeout_seconds),
        BUILDER_CONNECTION_KEY: FrontendBuilderController(settings.builds),
    }


async def recover_references(
    machine: ActionProductMachine, connections: dict[str, Any], restore: ReferenceRestore | None = None,
) -> bool:
    """Run before the install loop. A restore needs the original checkpoint and live evidence from each held peer."""
    prepared = await run_action(machine, connections, PrepareReferenceRestoreAction(), PrepareReferenceRestoreParams(restore=restore))
    if not restore:
        return True
    if not restore.previous:
        return False
    current = None
    peers, required = [], []
    for schema, scope in prepared.scopes:
        party = scope.participant
        binding = ReferenceBackend(machine, connections[RUNTIME_CONNECTION_KEY], schema, party.release_id, party.digest)
        inventory = await binding.inspect(scope)
        if party.installation_id == restore.installation:
            current = inventory
        else:
            peers.append(inventory)
            required.append((party, scope.epoch))
    if current is None:
        return False
    result = await machine.run(
        PRIVATE, RecoverReferenceAdmissionAction(),
        RecoverReferenceAdmissionParams(
            selected=current.participant, operation_id=restore.operation, epoch=current.epoch, previous=restore.previous,
            current=current, required=tuple(required), peers=tuple(peers),
        ), {},
    )
    if not result.verified:
        return False
    await run_action(machine, connections, CompleteReferenceRestoreAction(), CompleteReferenceRestoreParams(scopes=prepared.scopes))
    return True


async def run(
    settings: InstallerSettings | None = None, *, machine: ActionProductMachine | None = None,
    restore: ReferenceRestore | None = None,
) -> None:
    """Open the pool and run the loop until the process is stopped."""
    settings = settings or InstallerSettings.from_environment()
    writer = core_machine(settings.writer, machine=machine)
    async with writer, PostgresPool(settings.dsn, min_size=0, max_size=6) as pool:
        connections = connections_of(settings, pool)
        while True:
            try:
                recovered = await recover_references(writer.machine, connections, restore)
                break
            except HandleError:
                if restore is not None:
                    raise
                logging.getLogger(__name__).warning("Database unavailable during installer startup, retrying in one minute")
                await asyncio.sleep(60)
        if not recovered:
            raise ValueError("reference restoration remains held")
        removals = {
            REGISTRY: PerCallConnection(
                factory=lambda: PluginRegistryStorage(
                    connection_params={
                        "dsn": settings.dsn, "server_settings": {"search_path": settings.schemas.search_path("plugins")},
                    },
                    schemas=settings.schemas, selection_link=settings.extensions_dir, removal_dsn=settings.dsn,
                ),
                finalize=lambda store: cast(PluginRegistryStorage, store).close(),
            ),
            WHEELS_CONNECTION_KEY: connections[WHEELS_CONNECTION_KEY],
        }
        ready = asyncio.Event()
        async with removal_listener(settings.removal_socket, writer.machine, connections, worker_ready=ready), asyncio.TaskGroup() as tasks:
            discovery = tasks.create_task(run_removals(writer.machine, removals, settings, ready))
            try:
                await run_forever(writer.machine, connections, settings.period_seconds)
            finally:
                ready.clear()
                discovery.cancel()


async def add_version(purl: str, sha256: str, settings: InstallerSettings | None = None, *, machine: ActionProductMachine | None = None) -> str:
    """Add a public version to the marketplace; the loop checks it on its next round. Answer the version's id."""
    settings = settings or InstallerSettings.from_environment()
    writer = core_machine(settings.writer, machine=machine)
    async with writer, PostgresPool(settings.dsn, min_size=1, max_size=1) as pool:
        result = await run_action(
            writer.machine, connections_of(settings, pool), AddMarketplaceVersionAction(), AddVersionParams(purl=purl, sha256=sha256)
        )
    return str(result.version_id)


async def add_wheel(path: Path, settings: InstallerSettings | None = None) -> str:
    """Keep a wheel at hand in the store and add it to the marketplace as pkg:generic. Answer the version's id."""
    settings = settings or InstallerSettings.from_environment()
    data = path.read_bytes()
    contents = read_wheel(data)
    sha256 = WheelStorage(settings.wheel_store, settings.wheel_max_bytes).put(data)
    purl = PackageURL(
        type="generic", name=contents.dist_name, version=contents.dist_version, qualifiers={"checksum": f"sha256:{sha256}"}
    ).to_string()
    return await add_version(purl, sha256, settings)
