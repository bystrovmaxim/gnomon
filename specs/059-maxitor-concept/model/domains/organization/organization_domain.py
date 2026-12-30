from __future__ import annotations

from aoa.action_machine.domain import BaseDomain


class OrganizationDomain(BaseDomain):
    """Organization membership and boundaries exist before business plugins are installed."""

    name = "organization"
    description = "Core membership and boundary associations, with the access rules proposed in #16"
