"""Intake and delivery of Maxitor events."""

from aoa.action_machine.domain import BaseDomain


class EventsDomain(BaseDomain):
    name = "events"
    description = "Durable intake of organization events"
    events = ()
