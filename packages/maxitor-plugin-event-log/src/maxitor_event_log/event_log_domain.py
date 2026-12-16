"""The journal records existing events and has no public event offers."""

from aoa.action_machine.domain import BaseDomain


class EventLogDomain(BaseDomain):
    name = "event_log"
    description = "The organization's event history"
    events = ()
