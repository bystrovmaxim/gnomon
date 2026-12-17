# packages/maxitor/tools/plugin-installer/maxitor/plugin_installer/setup.py
"""The installed, noninteractive setup command. No web route or background service."""

import argparse
import asyncio
import os
import pwd
import sys
from functools import partial
from pathlib import Path

import asyncpg
from maxitor.plugin_installer.extensions.settings import Host
from maxitor.plugin_installer.extensions.setup_action import SETUP, SetupAction, SetupParams, SetupResult, prepare
from maxitor.plugin_installer.extensions.setup_controller import SetupController
from maxitor.plugin_installer.loop import run_action
from maxitor.plugin_installer.settings import InstallerSettings

from aoa.action_machine.graph.node_graph_coordinator_factory import create_node_graph_coordinator
from aoa.action_machine.runtime.action_product_machine import ActionProductMachine


async def _run(path: Path, settings: InstallerSettings) -> SetupResult:
    if not settings.extensions_dir:
        raise ValueError("setup requires MAXITOR_EXTENSIONS_DIR")
    uid = pwd.getpwnam(settings.core_user).pw_uid if settings.core_user else os.geteuid()
    link = settings.extensions_dir
    host = Host(link.parent.resolve() / link.name, settings.dsn, uid, settings.schemas)
    machine = ActionProductMachine(graph_coordinator=create_node_graph_coordinator())
    controller = SetupController(partial(prepare, host))
    result: SetupResult = await run_action(machine, {SETUP: controller}, SetupAction(), SetupParams(profile=str(path)))
    return result


def main(args: list[str]) -> int:
    """Return 2 for usage and 1 for a refused deployment. Never echo subprocess or database errors."""
    parser = argparse.ArgumentParser(prog="maxitor setup")
    parser.add_argument("--profile", required=True, type=Path)
    profile = parser.parse_args(args).profile
    if not profile.is_file() or profile.is_symlink():
        print("setup: missing or unsafe profile", file=sys.stderr)
        return 1
    if not os.getenv("MAXITOR_EXTENSIONS_DIR") or not os.getenv("MAXITOR_INSTALLER_DSN"):
        print("setup requires MAXITOR_EXTENSIONS_DIR and MAXITOR_INSTALLER_DSN", file=sys.stderr)
        return 1
    try:
        result = asyncio.run(_run(profile, InstallerSettings.from_environment(preparing=True)))
    except (KeyError, ValueError, OSError, RuntimeError, asyncpg.PostgresError):
        print("setup: check host settings, installer access and deployment permissions", file=sys.stderr)
        return 1
    print(result.report, file=sys.stdout if result.accepted else sys.stderr)
    return 0 if result.accepted else 1
