"""Intake and delivery of Maxitor events."""

from aoa.action_machine.domain import BaseDomain
from maxitor_events.event_delivery_skipped_event import EventDeliverySkippedEvent


class EventsDomain(BaseDomain):
    name = "events"
    description = "Durable intake of organization events"
    events = (EventDeliverySkippedEvent,)
