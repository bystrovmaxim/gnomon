"""Internal authority for explicit loss and restoration of optional event coverage."""

from aoa.action_machine.auth import ApplicationRole


class EventAuthorityRole(ApplicationRole):
    """Only the core may construct this context. There is no token mapping."""

    name = "event-authority"
    description = "The core confirming access for an exact optional event period"
