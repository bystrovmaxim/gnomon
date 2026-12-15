"""The private history of the stand extension."""

from aoa.action_machine.domain import BaseDomain


class ProbeDomain(BaseDomain):
    name = "probe"
    description = "Observations of the running core"
    events = ()
