"""Ownership of the example's read-only actions."""

from aoa.action_machine.domain import BaseDomain


class DiagramDomain(BaseDomain):
    name = "diagram_example"
    description = "Two immutable graph snapshots"
    events = ()
