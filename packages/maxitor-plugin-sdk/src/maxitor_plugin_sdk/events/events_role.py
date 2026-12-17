"""Dedicated delivery authority, excluded from the ordinary user and service registry."""

from aoa.action_machine.auth import ApplicationRole


class EventsRole(ApplicationRole):
    name = "events"
    description = "Deliver one authorized event to this subscriber"
