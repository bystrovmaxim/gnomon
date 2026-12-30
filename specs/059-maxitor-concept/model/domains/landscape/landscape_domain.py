from __future__ import annotations

from aoa.action_machine.domain import BaseDomain


class LandscapeDomain(BaseDomain):
    """The boundary's C4 landscape: Software Systems, containers and interfaces. Depends on organization and backbone."""

    name = "landscape"
    description = "Levels C1 and C2: the boundary's Software Systems, their containers and interfaces; C3 is in the container's graph"
