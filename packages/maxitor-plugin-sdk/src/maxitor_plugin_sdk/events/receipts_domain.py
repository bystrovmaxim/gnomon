"""Mechanics shared by all receivers of one plugin."""

from aoa.action_machine.domain import BaseDomain


class ReceiptsDomain(BaseDomain):
    name = "event_receipts"
    description = "The subscriber's durable duplicate protection"
    events = ()
