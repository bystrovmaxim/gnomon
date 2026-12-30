from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Annotated

from pydantic import Field

from aoa.action_machine.domain import (
    AssociationMany,
    AssociationOne,
    BaseCoreEntity,
    BaseStateEntity,
    Inverse,
    Lifecycle,
    value,
)
from aoa.action_machine.intents.entity import entity

from .organization_domain import OrganizationDomain

if TYPE_CHECKING:
    from .boundary_core_entity import BoundaryCoreEntity
    from .organization_core_entity import OrganizationCoreEntity


class UserStateEntity(BaseStateEntity):
    """A user's state in the organization: active or blocked; removed is the lifecycle's terminal state only."""

    sort_order: int = Field(default=0, description="Display order of the states")

    ACTIVE = value(code="active", display_name="Active", sort_order=1)
    BLOCKED = value(code="blocked", display_name="Blocked", sort_order=2)
    REMOVED = value(code="removed", display_name="Removed", sort_order=3)


class UserLifecycle(Lifecycle[UserStateEntity]):
    """
    A user appears active — as the first administrator who registered the organization, or by accepting an
    invitation — and is blocked and unblocked from then on; a user is never removed. Removed is the terminal state
    that AOA requires to be reachable in the declared graph; no application action takes that edge.
    """

    _template = (
        Lifecycle()
        .state(UserStateEntity.ACTIVE)
        .to(UserStateEntity.BLOCKED)
        .initial()
        .state(UserStateEntity.BLOCKED)
        .to(UserStateEntity.ACTIVE, UserStateEntity.REMOVED)
        .intermediate()
        .state(UserStateEntity.REMOVED)
        .final()
    )


@entity(
    description=(
        "A platform account has one or more sign-ins and at most one user per organization. "
        "Each membership has its own profile, administrator role and state. Login email stays with the platform."
    ),
    domain=OrganizationDomain,
)
class UserCoreEntity(BaseCoreEntity):
    """
    AI-CORE-BEGIN
    ROLE: One platform account's membership in one organization.
    CONTRACT: All sign-ins for the account use the same membership here. The core records the
        boundaries where the user works. The separate grants and ownership below are proposed in #16.
    INVARIANTS: Blocking this membership prevents entry from the next request and leaves the
        account's other memberships unchanged. A business assignment cannot confer access.
        Plugins keep their own assignments and refer to this user within the same organization.
    AI-CORE-END
    """

    id: str = Field(description="Identifier of the user's membership in this organization")
    name: str = Field(description="The user's name in this organization")
    job_title: str | None = Field(
        default=None, max_length=160, description="Optional job title in this organization, independent of permissions"
    )
    status: UserLifecycle = Field(
        description=(
            "Active or blocked in this organization only. The core declares the terminal state removed "
            "but provides no removal action."
        )
    )
    is_admin: bool = Field(
        default=False,
        description="Administrator of this organization only. The last active administrator cannot be blocked or demoted.",
    )

    organization: Annotated[
        AssociationOne[OrganizationCoreEntity],
        Inverse(OrganizationCoreEntity, "users"),
    ] = Field(description="The organization in which this membership applies")

    granted_boundaries: Annotated[
        AssociationMany[BoundaryCoreEntity],
        Inverse(BoundaryCoreEntity, "granted_users"),
    ] = Field(
        description="Proposed in #16. Closed boundaries in this organization that explicitly admit this active member."
    )

    owned_boundaries: Annotated[
        AssociationMany[BoundaryCoreEntity],
        Inverse(BoundaryCoreEntity, "owner"),
    ] = Field(
        description="Proposed in #16. Boundaries in this organization whose grants the user manages while active."
    )

    created_at: datetime = Field(description="When the record was created")
    updated_at: datetime | None = Field(
        default=None, description="When the record last changed; empty if it has not changed yet"
    )
