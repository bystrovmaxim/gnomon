from __future__ import annotations

from aoa.action_machine.domain import BaseDomain


class BackboneDomain(BaseDomain):
    """The business functions of a boundary. Depends on organization."""

    name = "backbone"
    description = "The boundary's ordered business functions and the people responsible for them"
