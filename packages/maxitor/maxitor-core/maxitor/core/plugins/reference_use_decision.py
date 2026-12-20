"""The effective state of one declared use in an organization."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ReferenceUseDecision:
    """A compatible declaration alone grants no access to any object."""

    consumer: str
    owner: str
    target: str
    source: str
    relation: str
    optional: bool
    reason: str
