# packages/maxitor/tools/plugin-installer/maxitor/plugin_installer/extensions/setup_controller.py
"""The setup action's one host capability. No DSN or secret crosses the action boundary."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path

from maxitor_plugin_sdk.extensions.lock import Lock

from aoa.action_machine.intents.meta import meta
from aoa.action_machine.resources import BaseController


@dataclass(frozen=True)
class Outcome:
    """Selected public facts and a separate warning for a lost acknowledgment."""

    lock: Lock
    warning: str = ""


@meta(description="Prepare a complete extension release on the installer host and atomically select it")
class SetupController(BaseController):
    """Only the installer process supplies this operation to the machine."""

    def __init__(self, operation: Callable[[Path], Awaitable[Outcome]]) -> None:
        self._operation = operation

    @classmethod
    def get_wrapper_class(cls) -> None:
        """This single-use controller holds no open transaction or connection."""
        return None

    async def publish(self, profile: Path) -> Outcome:
        """Run the fixed operation with the host's configured identities and database."""
        return await self._operation(profile)
