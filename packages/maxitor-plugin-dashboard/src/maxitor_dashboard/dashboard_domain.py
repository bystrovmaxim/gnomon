"""The independent dashboard and its optional item view."""

from aoa.action_machine.domain import BaseDomain


class DashboardDomain(BaseDomain):
    name = "dashboard"
    description = "Read a title through the current member's optional connection"
    events = ()
