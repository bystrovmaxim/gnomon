from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Annotated

from pydantic import Field

from aoa.action_machine.domain import BaseCoreEntity, CompositeMany, Inverse
from aoa.action_machine.intents.entity import entity

from .organization_domain import OrganizationDomain

if TYPE_CHECKING:
    from .boundary_core_entity import BoundaryCoreEntity
    from .user_core_entity import UserCoreEntity


@entity(
    description="A Maxitor account: one or more boundaries and the users who work with them",
    domain=OrganizationDomain,
)
class OrganizationCoreEntity(BaseCoreEntity):
    """
    AI-CORE-BEGIN
    ROLE: A Maxitor account; a studio with three clients has one organization and three boundaries.
    CONTRACT: Its boundaries and its users belong to it (composition).
    INVARIANTS: Not a legal entity and not a boundary; organizations are isolated from each other.
    AI-CORE-END
    """

    id: str = Field(description="Organization id")
    name: str = Field(description="Organization name, for example the studio's name")

    users: Annotated[
        CompositeMany[UserCoreEntity],
        Inverse(UserCoreEntity, "organization"),
    ] = Field(description="The organization's users")

    boundaries: Annotated[
        CompositeMany[BoundaryCoreEntity],
        Inverse(BoundaryCoreEntity, "organization"),
    ] = Field(description="The boundaries the organization runs")

    created_at: datetime = Field(description="When the record was created")
    updated_at: datetime | None = Field(
        default=None, description="When the record last changed; empty if it has not changed yet"
    )
