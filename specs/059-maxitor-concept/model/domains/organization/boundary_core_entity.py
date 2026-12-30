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
    description="All of ours that serves one end-to-end business process; the frame of the map and the landscape",
    domain=OrganizationDomain,
)
class BoundaryCoreEntity(BaseCoreEntity):
    """
    AI-CORE-BEGIN
    ROLE: The frame of the story map and of the C4 landscape; everything in them belongs to exactly one boundary.
    CONTRACT: Defined by its end-to-end business process, not by a legal entity and not by infrastructure.
        Belongs to exactly one organization.
    INVARIANTS: A studio that works for three clients runs three boundaries in one organization;
        a holding with unrelated businesses runs one per business. There is exactly one map. Every
        Software System and every container is recorded in exactly one boundary. Only users of the
        boundary's organization have access to it: to an open one — all of them, to a closed one —
        those listed explicitly. The owner opens it, closes it and grants access; without an active
        owner the administrator does. The administrator changes the owner, and only when there is no
        active owner.
        The boundary is the core's frame and knows nothing of what hangs on it: its backbone, map,
        Software Systems, containers and initiatives live in the other plugins and point at the
        boundary one way.
    AI-CORE-END
    """

    id: str = Field(description="Boundary id")
    name: str = Field(description="Boundary name; it also names the end-to-end process, for example development")
    description: str = Field(description="What the process is and why it is set up and improved")
    is_open: bool = Field(
        description="Whether the boundary is open: an open one is available to every user of the organization, a closed one only to those listed",
    )

    organization: Annotated[
        AssociationOne[OrganizationCoreEntity],
        Inverse(OrganizationCoreEntity, "boundaries"),
    ] = Field(description="The organization that runs the boundary")

    granted_users: Annotated[
        AssociationMany[UserCoreEntity],
        Inverse(UserCoreEntity, "granted_boundaries"),
    ] = Field(
        description="Users of the organization granted access explicitly; it applies while the boundary is closed",
    )

    owner: Annotated[
        AssociationOne[UserCoreEntity] | None,
        Inverse(UserCoreEntity, "owned_boundaries"),
    ] = Field(
        default=None,
        description="The boundary's owner: opens, closes and grants access; replaced only when not active",
    )

    created_at: datetime = Field(description="When the record was created")
    updated_at: datetime | None = Field(
        default=None, description="When the record last changed; empty if it has not changed yet"
    )
