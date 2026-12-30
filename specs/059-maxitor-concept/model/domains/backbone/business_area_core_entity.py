from __future__ import annotations

from datetime import datetime
from typing import Annotated

from pydantic import Field

from aoa.action_machine.domain import AssociationOne, BaseCoreEntity, NoInverse
from aoa.action_machine.intents.entity import entity
from domains.organization.boundary_core_entity import BoundaryCoreEntity
from domains.organization.user_core_entity import UserCoreEntity

from .backbone_domain import BackboneDomain


@entity(
    description=(
        "An ordered business function. It cannot be deleted while it funds a product, manages an integration, "
        "is served by a system or has a Story Map stage."
    ),
    domain=BackboneDomain,
)
class BusinessAreaCoreEntity(BaseCoreEntity):
    """
    AI-CORE-BEGIN
    ROLE: One business function on a boundary's backbone, for example Sales or Finance.
    CONTRACT: Appoint, replace or clear the responsible user without changing the function's identity,
        position, boundary, business relationships or access grants. Revocation ends access immediately.
        Preserve the assignment and its history. Authorized readers can distinguish a vacancy from
        an assigned user who lacks access. Restoration clears that indication for the same assignee.
    INVARIANTS: Each consumer protects its own references through the SDK. Funding a product, managing
        an integration, being served by a system and grouping a stage each prevent deletion, even when
        the same system uses this function twice. The consumer must protect a replacement in the same
        boundary before releasing a required reference, or explicitly clear an optional use. Refusal
        leaves all records intact. Reservations, pending releases and confirmed uses remain effective
        until the final release, even while the consumer is offline.
    AI-CORE-END
    """

    id: str = Field(description="Stable business function id")
    name: str = Field(description="Business function name, for example Sales or Finance")
    position: int = Field(description="Position within this boundary's backbone, starting at zero", ge=0)

    boundary: Annotated[
        AssociationOne[BoundaryCoreEntity],
        NoInverse(),
    ] = Field(description="The one boundary whose backbone contains this function")

    owner: Annotated[
        AssociationOne[UserCoreEntity] | None,
        NoInverse(),
    ] = Field(
        default=None,
        description=(
            "Responsible user from the same organization. A vacancy has no assignee. Assignment grants no access. "
            "Loss of access takes effect immediately and preserves the assignment and its history."
        ),
    )

    created_at: datetime = Field(description="When the record was created")
    updated_at: datetime | None = Field(
        default=None, description="When the record last changed; empty if it has not changed yet"
    )
