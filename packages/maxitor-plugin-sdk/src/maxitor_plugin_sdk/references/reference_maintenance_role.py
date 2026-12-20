"""Private host role excluded from every token role map."""

from aoa.action_machine.auth import ApplicationRole


class ReferenceMaintenanceRole(ApplicationRole):
    name = "reference-maintenance"
    description = "A reviewed backend running in isolation for reference maintenance"
