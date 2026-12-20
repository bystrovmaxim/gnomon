"""One permitted relation to an object in a direct dependency."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ReferenceUse:
    """The owner passport ID and the exact public target, source and relation names."""

    owner: str
    target: str
    source: str
    relation: str
