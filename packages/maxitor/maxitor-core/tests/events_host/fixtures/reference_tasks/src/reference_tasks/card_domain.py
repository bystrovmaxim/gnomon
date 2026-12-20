"""A small versioned business domain, independent of event delivery."""

from aoa.action_machine.domain import BaseDomain

from .passport import PASSPORT


class CardDomain(BaseDomain):
    name = PASSPORT["name"]
    description = PASSPORT["title"]
    events = ()
