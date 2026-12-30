from __future__ import annotations

from aoa.action_machine.domain import BaseDomain


class OrganizationDomain(BaseDomain):
    """The core: the organization, its users, its boundaries and access to them. Depends on nothing."""

    name = "organization"
    description = "The core: the organization, its users and boundaries, and which users work with which boundaries"
