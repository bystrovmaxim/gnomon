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
    description="The upper level of the backbone: a large part of the boundary's end-to-end process",
    domain=BackboneDomain,
)
class BusinessAreaCoreEntity(BaseCoreEntity):
    """
    AI-CORE-BEGIN
    ROLE: A large part of the end-to-end process, for example the land bank, design or finance.
    CONTRACT: Belongs to exactly one boundary and has its place in order from left to right. The
        boundary does not know its business areas: the backbone plugin depends on the core, not
        the other way round.
    INVARIANTS: Not an AOA domain. A domain is an area inside the code of one application, while a
        business area is a part of the business on the boundary's map; they may overlap, but
        neither follows from the other. The backbone defines the boundary's edge: nothing
        that is not on it gets developed.
    AI-CORE-END
    """

    id: str = Field(description="Business area id")
    name: str = Field(description="Area name, for example the land bank or construction")
    position: int = Field(description="Place on the backbone, counting from the left", ge=0)

    boundary: Annotated[
        AssociationOne[BoundaryCoreEntity],
        NoInverse(),
    ] = Field(description="The boundary whose backbone this area is part of; the core does not list its areas")

    owner: Annotated[
        AssociationOne[UserCoreEntity] | None,
        NoInverse(),
    ] = Field(default=None, description="The user who owns the area; empty until an owner is appointed")

    created_at: datetime = Field(description="When the record was created")
    updated_at: datetime | None = Field(
        default=None, description="When the record last changed; empty if it has not changed yet"
    )
