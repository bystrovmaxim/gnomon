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
    description="A person who works in Maxitor; not the C4 Person who uses the digital products",
    domain=OrganizationDomain,
)
class UserCoreEntity(BaseCoreEntity):
    """
    AI-CORE-BEGIN
    ROLE: A person who works in Maxitor: sees boundaries and is accountable for parts of their map and landscape.
    CONTRACT: Belongs to exactly one organization. Has access to every open boundary of the
        organization and to the closed ones where they are listed explicitly. May own a boundary,
        a release slice, a business area, a stage, a user story, a digital product and our container.
        The state follows UserLifecycle: active and blocked; removed is terminal for AOA only. An organization
        administrator invites, blocks and unblocks users, creates boundaries and appoints the owner of
        a boundary that has no active owner.
    INVARIANTS: Owns only what lies in a boundary they have access to. An organization always has
        at least one active administrator.
        A blocked user does not work in Maxitor; what they owned stays theirs until the
        owner is changed, and it is visible that the owner is blocked.
        The core knows nothing of the other plugins: what a user owns there — business areas, stages,
        stories, products, containers, slices — and the initiatives they authored are read from those
        plugins' entities, which point at the user one way.
    AI-CORE-END
    """

    id: str = Field(description="User id")
    name: str = Field(description="User name")
    email: str = Field(description="The email the invitation was sent to and the user signs in with")
    status: UserLifecycle = Field(
        description="The user's state: active or blocked; removed is a declared terminal state only"
    )
    is_admin: bool = Field(
        default=False,
        description="Organization administrator: invites, blocks and unblocks users, creates boundaries",
    )

    organization: Annotated[
        AssociationOne[OrganizationCoreEntity],
        Inverse(OrganizationCoreEntity, "users"),
    ] = Field(description="The organization the user belongs to")

    granted_boundaries: Annotated[
        AssociationMany[BoundaryCoreEntity],
        Inverse(BoundaryCoreEntity, "granted_users"),
    ] = Field(description="Closed boundaries the user is listed in explicitly; open ones are accessible anyway")

    owned_boundaries: Annotated[
        AssociationMany[BoundaryCoreEntity],
        Inverse(BoundaryCoreEntity, "owner"),
    ] = Field(description="Boundaries the user owns and manages access to")

    created_at: datetime = Field(description="When the record was created")
    updated_at: datetime | None = Field(
        default=None, description="When the record last changed; empty if it has not changed yet"
    )
