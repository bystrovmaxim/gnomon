from __future__ import annotations

from domains.organization.boundary_core_entity import BoundaryCoreEntity
from domains.organization.organization_core_entity import OrganizationCoreEntity
from domains.organization.user_core_entity import UserCoreEntity

from aoa.action_machine.intents.entities import entities
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.resources import BaseStorage


@meta(description="Stores the core: organizations, users and boundaries")
@entities(OrganizationCoreEntity, UserCoreEntity, BoundaryCoreEntity)
class OrganizationStorage(BaseStorage):
    """Stores the core: organizations, users and boundaries; the design never opens it."""
