"""The plugin-local reference protocol."""

from aoa.action_machine.domain import BaseDomain


class ReferencesDomain(BaseDomain):
    name = "protected_references"
    description = "Object lifetimes and durable protection across independently installed plugins"
    events = ()
