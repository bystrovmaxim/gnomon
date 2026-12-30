from __future__ import annotations

from aoa.action_machine.domain import BaseDomain


class BackboneDomain(BaseDomain):
    """The business areas of a boundary. Depends on organization."""

    name = "backbone"
    description = "The ordered business areas that define the boundary's edge"
