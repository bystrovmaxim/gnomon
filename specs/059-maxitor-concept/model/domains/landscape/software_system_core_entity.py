from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Annotated

from pydantic import Field

from aoa.action_machine.domain import (
    AssociationMany,
    AssociationOne,
    BaseCoreEntity,
    CompositeMany,
    Inverse,
    NoInverse,
    Specialization,
)
from aoa.action_machine.intents.entity import entity
from domains.backbone.business_area_core_entity import BusinessAreaCoreEntity
from domains.organization.boundary_core_entity import BoundaryCoreEntity

from .landscape_domain import LandscapeDomain
from .software_system_kind_enum_entity import SoftwareSystemKindEnumEntity

if TYPE_CHECKING:
    from .container_core_entity import ContainerCoreEntity
    from .digital_product_spec_entity import DigitalProductSpecEntity
    from .external_system_spec_entity import ExternalSystemSpecEntity


@entity(
    description="A digital product or an external system in one boundary. Each has one responsible function and can serve several functions.",
    domain=LandscapeDomain,
)
class SoftwareSystemCoreEntity(BaseCoreEntity):
    """
    AI-CORE-BEGIN
    ROLE: The head of the Software System generalization: what a digital product and an external system share.
    CONTRACT: Choose one responsible function and independently select the functions served.
        Both roles can point to the same function and each protects it separately. Changing the
        funder, transferring the last container or adding stories leaves the selection intact.
    INVARIANTS: All functions and containers belong to the system's boundary. Only explicitly
        selected functions determine grouping, even before the first container or story exists.
        Trace dependencies through the interfaces consumed by this system's containers.
    AI-CORE-END
    """

    id: str = Field(description="Software System id")
    name: str = Field(description="Name, for example FSM, billing, the state housing system or a bank")
    description: str = Field(description="What it is: what value it gives or why we integrate with it")

    boundary: Annotated[
        AssociationOne[BoundaryCoreEntity],
        NoInverse(),
    ] = Field(description="The boundary in which the system and its business relationships are recorded")

    kind: Annotated[
        Specialization[DigitalProductSpecEntity | ExternalSystemSpecEntity, SoftwareSystemKindEnumEntity],
        Inverse(field_name="software_system"),
    ] = Field(description="The Software System's kind: a digital product or an external system")

    responsible_function: Annotated[
        AssociationOne[BusinessAreaCoreEntity],
        NoInverse(),
    ] = Field(
        description="One function in the same boundary funds the product or takes responsibility for the external integration."
    )

    served_functions: Annotated[
        AssociationMany[BusinessAreaCoreEntity],
        NoInverse(),
    ] = Field(
        description=(
            "Distinct functions selected in this boundary, optionally including the responsible function. "
            "Each can be served by many systems. Group only by this selection in Backbone order. "
            "An empty selection leaves the system ungrouped."
        )
    )

    containers: Annotated[
        CompositeMany[ContainerCoreEntity],
        Inverse(ContainerCoreEntity, "software_system"),
    ] = Field(
        description="Containers owned by this system. A product can start empty. An external system has exactly one entry container."
    )

    created_at: datetime = Field(description="When the record was created")
    updated_at: datetime | None = Field(
        default=None, description="When the record last changed; empty if it has not changed yet"
    )
