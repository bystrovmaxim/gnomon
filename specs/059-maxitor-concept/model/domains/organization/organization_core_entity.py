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
    description=(
        "An organization keeps its data separate and always has at least one active administrator. "
        "This view covers its members and boundaries. It omits invitations, invitation policy and plugin installations."
    ),
    domain=OrganizationDomain,
)
class OrganizationCoreEntity(BaseCoreEntity):
    """
    AI-CORE-BEGIN
    ROLE: The tenant that owns its users and boundaries. A studio can keep two client projects
        in separate boundaries of one organization before installing any business plugin.
    CONTRACT: The core creates the organization with its first administrator. This four-domain
        overview leaves account identity, sign-ins, invitations and plugin management to the core.
    INVARIANTS: Organizations are isolated. The unique address code never changes. The last active
        administrator cannot be blocked or demoted.
    AI-CORE-END
    """

    id: str = Field(description="Organization id")
    name: str = Field(description="Organization name, for example the studio's name")
    code: str = Field(description="Unique, permanent organization code used in the workspace address /w/<code>")

    users: Annotated[
        CompositeMany[UserCoreEntity],
        Inverse(UserCoreEntity, "organization"),
    ] = Field(description="Memberships in this organization, with at most one user per platform account")

    boundaries: Annotated[
        CompositeMany[BoundaryCoreEntity],
        Inverse(BoundaryCoreEntity, "organization"),
    ] = Field(description="Independent boundaries in this organization. Access to one gives no rights in another.")

    created_at: datetime = Field(description="When the record was created")
    updated_at: datetime | None = Field(
        default=None, description="When the record last changed; empty if it has not changed yet"
    )
