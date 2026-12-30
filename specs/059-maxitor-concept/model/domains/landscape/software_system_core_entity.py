from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Annotated

from pydantic import Field

from aoa.action_machine.domain import AssociationOne, BaseCoreEntity, Inverse, NoInverse, Specialization
from aoa.action_machine.intents.entity import entity
from domains.organization.boundary_core_entity import BoundaryCoreEntity

from .landscape_domain import LandscapeDomain
from .software_system_kind_enum_entity import SoftwareSystemKindEnumEntity

if TYPE_CHECKING:
    from .digital_product_spec_entity import DigitalProductSpecEntity
    from .external_system_spec_entity import ExternalSystemSpecEntity


@entity(
    description="The top C4 level inside a boundary: something that makes sense on its own, without looking inside",
    domain=LandscapeDomain,
)
class SoftwareSystemCoreEntity(BaseCoreEntity):
    """
    AI-CORE-BEGIN
    ROLE: The head of the Software System generalization: what a digital product and an external system share.
    CONTRACT: Belongs to exactly one boundary and has exactly one kind — one of the specializations.
    INVARIANTS: The word itself is vague, so a Software System is spoken of only through its kind.
        There are no fields linking one Software System to another: such links are derived from the
        links of its containers. The list of Software Systems and their containers are entered by hand:
        they are not in the code. The Software System does not know the stories whose requirements
        arise in it: they live in the story map plugin and point at it one way.
    AI-CORE-END
    """

    id: str = Field(description="Software System id")
    name: str = Field(description="Name, for example FSM, billing, the state housing system or a bank")
    description: str = Field(description="What it is: what value it gives or why we integrate with it")

    boundary: Annotated[
        AssociationOne[BoundaryCoreEntity],
        NoInverse(),
    ] = Field(
        description="The boundary inside whose boundary, or on whose boundary, it stands; the core does not list its systems"
    )

    kind: Annotated[
        Specialization[DigitalProductSpecEntity | ExternalSystemSpecEntity, SoftwareSystemKindEnumEntity],
        Inverse(field_name="software_system"),
    ] = Field(description="The Software System's kind: a digital product or an external system")

    created_at: datetime = Field(description="When the record was created")
    updated_at: datetime | None = Field(
        default=None, description="When the record last changed; empty if it has not changed yet"
    )
