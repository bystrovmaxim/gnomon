"""Bind the installer's validated settings once per process without sharing providers between runtimes."""

from maxitor.core.plugins.installer_role import InstallerRole
from maxitor.plugin_installer.settings import InstallerSettings

from aoa.action_machine.context import Context, UserInfo, env

INSTALLER = Context(user=UserInfo(user_id="plugin-installer", roles=(InstallerRole,)))


def installer_context(settings: InstallerSettings) -> Context:
    """Provide only the cleanup limits to actions declaring the corresponding environment keys."""
    @env("removal_batch_size", settings.removal_batch_size)
    @env("removal_pause_ms", settings.removal_pause_ms)
    class InstallerContext(Context):
        """One installer with its own immutable batch and pause settings."""

    return InstallerContext(user=INSTALLER.user)
