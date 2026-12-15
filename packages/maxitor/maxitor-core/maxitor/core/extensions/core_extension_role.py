# packages/maxitor/maxitor-core/maxitor/core/extensions/core_extension_role.py
"""Authority for an internal socket invocation."""

from aoa.action_machine.auth import ApplicationRole


class CoreExtensionRole(ApplicationRole):
    """Granted only in a context created by the core for an approved binding."""

    name = "core-extension"
    description = "A verified core extension calling a granted private operation"
