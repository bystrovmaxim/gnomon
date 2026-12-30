from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Annotated

from pydantic import Field

from aoa.action_machine.domain import AssociationMany, AssociationOne, BaseCoreEntity, Inverse
from aoa.action_machine.intents.entity import entity

from .organization_domain import OrganizationDomain

if TYPE_CHECKING:
    from .organization_core_entity import OrganizationCoreEntity
    from .user_core_entity import UserCoreEntity


@entity(
    description=(
        "The core records the boundary's identity, name, organization and associated users "
        "(Boundary.users and User.boundaries). This association alone gives no explicit grant under the proposed #16 policy."
    ),
    domain=OrganizationDomain,
)
class BoundaryCoreEntity(BaseCoreEntity):
    """
    AI-CORE-BEGIN
    ROLE: The area a team chooses to work on. It represents the enterprise boundary on a C4
        System Landscape diagram and can cover a company, division, process, product or team.
    CONTRACT: The core associates users with boundaries in their own organization. The proposed
        policy in #16 admits active members to open boundaries and requires an explicit grant
        for closed content. An active owner manages grants. If the owner is absent or blocked,
        an administrator can manage grants and appoint an owner without gaining entry.
    INVARIANTS: One organization, no hierarchy or inherited access. Each boundary stands on
        its own before any plugin installation. Business plugins reference the boundary one way.
    AI-CORE-END
    """

    id: str = Field(description="Boundary id")
    name: str = Field(description="Name of the area, for example a client project")
    description: str = Field(description="Proposed in #16. What this boundary covers and why the team chose it.")
    is_open: bool = Field(
        description=(
            "Proposed in #16. Open boundaries admit all active members of the same organization. "
            "Closed boundaries require an explicit grant as well."
        ),
    )

    organization: Annotated[
        AssociationOne[OrganizationCoreEntity],
        Inverse(OrganizationCoreEntity, "boundaries"),
    ] = Field(description="The sole organization to which this independent boundary belongs")

    granted_users: Annotated[
        AssociationMany[UserCoreEntity],
        Inverse(UserCoreEntity, "granted_boundaries"),
    ] = Field(
        description=(
            "Proposed in #16. Explicit grants admit only active members of this organization to this closed boundary. "
            "An administrator needs a grant too."
        ),
    )

    owner: Annotated[
        AssociationOne[UserCoreEntity] | None,
        Inverse(UserCoreEntity, "owned_boundaries"),
    ] = Field(
        default=None,
        description=(
            "Proposed in #16. The active owner manages grants. Without an active owner, an administrator can "
            "manage grants and appoint an owner. Recovery alone gives no access to closed content."
        ),
    )

    created_at: datetime = Field(description="When the record was created")
    updated_at: datetime | None = Field(
        default=None, description="When the record last changed; empty if it has not changed yet"
    )
