from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Annotated

from pydantic import Field

from aoa.action_machine.domain import (
    AssociationMany,
    AssociationOne,
    BaseSpecEntity,
    Classifier,
    Generalization,
    Inverse,
    NoInverse,
)
from aoa.action_machine.intents.entity import entity
from domains.organization.user_core_entity import UserCoreEntity

from .landscape_domain import LandscapeDomain
from .software_system_kind_enum_entity import SoftwareSystemKindEnumEntity

if TYPE_CHECKING:
    from .container_core_entity import ContainerCoreEntity
    from .software_system_core_entity import SoftwareSystemCoreEntity


@entity(
    description="A kind of Software System: something that gives people value by improving the boundary's business process",
    domain=LandscapeDomain,
)
class DigitalProductSpecEntity(BaseSpecEntity):
    """
    AI-CORE-BEGIN
    ROLE: The carrier of value for the people who use it; not a service but a set of containers that give value together.
    CONTRACT: Gathers one or more containers but does not contain them: one container may work for
        several products, and the containers belong to the boundary.
    INVARIANTS: All of a product's containers belong to the same boundary as the product.
    AI-CORE-END
    """

    id: str = Field(description="Digital product id; the same as its Software System's")

    software_system: Annotated[
        Generalization[SoftwareSystemCoreEntity],
        Classifier(variant=SoftwareSystemKindEnumEntity.DIGITAL_PRODUCT),
        Inverse(SoftwareSystemCoreEntity, "kind"),
    ] = Field(description="The Software System this product is a kind of")

    containers: Annotated[
        AssociationMany[ContainerCoreEntity],
        Inverse(ContainerCoreEntity, "digital_products"),
    ] = Field(description="The containers that together give the product's value, including supporting ones")

    owner: Annotated[
        AssociationOne[UserCoreEntity] | None,
        NoInverse(),
    ] = Field(default=None, description="The user who owns the product; empty until an owner is appointed")

    created_at: datetime = Field(description="When the record was created")
    updated_at: datetime | None = Field(
        default=None, description="When the record last changed; empty if it has not changed yet"
    )
