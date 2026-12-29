# packages/maxitor/tools/plugin-installer/maxitor/plugin_installer/loop.py
"""
The installer's loop: on start and then every period, take up the queue and finish each row in a call of its own.

::

    TakeUpPendingAction ──► for each version: CheckVersionAction
                        └─► for each install: BuildFrontendAction, then DeployAndInstallAction
    MoveFrontendGenerationAction ──► for each enabled version without a build for this core: BuildFrontendAction
                                 └─► MoveFrontendGenerationAction again: the site moves once all are built
    the database refuses the connection ──► ReportConnectionRefusedAction, and the next round tries again
    independently, TakeUpRemovalsAction ──► two workers running RunPluginRemovalAction

Every step is an action of the domain plugins run by the machine with the installer's own context; there is no
route. A row another installer holds is left to it; a failed row records its reason and the loop goes on.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Mapping
from time import monotonic
from typing import Any
from uuid import UUID

from maxitor.core.plugins.actions.build_frontend_action import BuildFrontendAction, BuildParams
from maxitor.core.plugins.actions.check_version_action import CheckParams, CheckVersionAction
from maxitor.core.plugins.actions.deploy_and_install_action import DeployAndInstallAction, DeployParams
from maxitor.core.plugins.actions.move_frontend_generation_action import MoveFrontendGenerationAction, MoveParams
from maxitor.core.plugins.actions.report_connection_refused_action import RefusedParams, ReportConnectionRefusedAction
from maxitor.core.plugins.actions.run_plugin_removal_action import RunPluginRemovalAction, RunPluginRemovalParams
from maxitor.core.plugins.actions.take_up_pending_action import TakeUpParams, TakeUpPendingAction
from maxitor.core.plugins.actions.take_up_removals_action import TakeUpRemovalsAction, TakeUpRemovalsParams
from maxitor.core.plugins.removal_target import RemovalTarget
from maxitor.plugin_installer.installer_context import INSTALLER, installer_context
from maxitor.plugin_installer.settings import InstallerSettings

from aoa.action_machine.context.context import Context
from aoa.action_machine.exceptions.handle_error import HandleError
from aoa.action_machine.resources.connection_scope import connection_scope
from aoa.action_machine.runtime.action_product_machine import ActionProductMachine

__all__ = ("INSTALLER", "declared", "one_round", "run_action", "run_forever", "run_removals", "upgrade_round")


def declared(action: type[Any], connections: Mapping[str, Any]) -> dict[str, Any]:
    """The connections an action declares, out of all the installer has."""
    return {info.key: connections[info.key] for info in getattr(action, "_connection_info", [])}


async def run_action(
    machine: ActionProductMachine, connections: Mapping[str, Any], action: Any, params: Any, *, context: Context = INSTALLER,
) -> Any:
    """Run one action with the connections it declares, each opened for this call and closed after it."""
    async with connection_scope(declared(type(action), connections)) as resolved:
        return await machine.run(context, action, params, resolved)


async def one_round(machine: ActionProductMachine, connections: Mapping[str, Any], *, started: bool) -> int:
    """Take up the queue once and finish every row; answer how many rows were worked on."""
    queue = await run_action(machine, connections, TakeUpPendingAction(), TakeUpParams(started=started))
    for version_id in queue.versions:
        await run_action(machine, connections, CheckVersionAction(), CheckParams(version_id=version_id))
    for install in queue.installs:
        # The frontend first and with no lock held: the deployment takes a version only once it is built.
        await run_action(machine, connections, BuildFrontendAction(), BuildParams(version_id=install.version_id))
        await run_action(
            machine,
            connections,
            DeployAndInstallAction(),
            DeployParams(organization_id=install.organization_id, row_id=install.row_id, version_id=install.version_id),
        )
    await upgrade_round(machine, connections)
    return len(queue.versions) + len(queue.installs)


async def upgrade_round(machine: ActionProductMachine, connections: Mapping[str, Any]) -> None:
    """Build, one at a time, what the running core version lacks; then let the site move to those builds."""
    upgrade = await run_action(machine, connections, MoveFrontendGenerationAction(), MoveParams())
    for version_id in upgrade.to_build:
        await run_action(machine, connections, BuildFrontendAction(), BuildParams(version_id=version_id))
    if upgrade.to_build:
        await run_action(machine, connections, MoveFrontendGenerationAction(), MoveParams())


async def run_forever(machine: ActionProductMachine, connections: Mapping[str, Any], period_seconds: float) -> None:
    """Round after round, ``period_seconds`` apart, until the process is stopped."""
    started = True
    while True:
        try:
            await one_round(machine, connections, started=started)
            started = False
        except HandleError as error:
            # The storage could not be opened: nothing was taken up, and the next round tries again, still as a start.
            await run_action(machine, connections, ReportConnectionRefusedAction(), RefusedParams(reason=str(error)[:500]))
        await asyncio.sleep(period_seconds)


async def run_removals(
    machine: ActionProductMachine, connections: Mapping[str, Any], settings: InstallerSettings, ready: asyncio.Event,
) -> None:
    """Scan on startup and each minute. A pair stays scheduled until its worker releases it."""
    context = installer_context(settings)
    queue: asyncio.Queue[RemovalTarget] = asyncio.Queue()
    scheduled: set[tuple[UUID, UUID]] = set()

    async def worker() -> None:
        while True:
            target = await queue.get()
            try:
                await run_action(
                    machine, connections, RunPluginRemovalAction(), RunPluginRemovalParams(target=target), context=context,
                )
            except Exception as error:
                logging.getLogger(__name__).warning("Removal stopped until the next scan (%s)", type(error).__name__)
            finally:
                scheduled.discard((target.organization, target.plugin))
                queue.task_done()

    try:
        async with asyncio.TaskGroup() as workers:
            for _ in range(2):
                workers.create_task(worker())
            while True:
                started = monotonic()
                try:
                    async with asyncio.timeout(60):
                        pending = await run_action(
                            machine, connections, TakeUpRemovalsAction(), TakeUpRemovalsParams(), context=context,
                        )
                except Exception as error:
                    ready.clear()
                    logging.getLogger(__name__).warning("Removal discovery unavailable (%s)", type(error).__name__)
                else:
                    for target in pending.targets:
                        key = (target.organization, target.plugin)
                        if key not in scheduled:
                            scheduled.add(key)
                            queue.put_nowait(target)
                    ready.set()
                await asyncio.sleep(max(0.0, 60 - (monotonic() - started)))
    finally:
        ready.clear()
