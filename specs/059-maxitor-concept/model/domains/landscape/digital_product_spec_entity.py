from __future__ import annotations

from typing import TYPE_CHECKING, Annotated

from pydantic import Field

from aoa.action_machine.domain import (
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
    from .software_system_core_entity import SoftwareSystemCoreEntity


@entity(
    description="A product can start empty. Before deletion, transfer or separately remove all its containers and clear incoming references.",
    domain=LandscapeDomain,
)
class DigitalProductSpecEntity(BaseSpecEntity):
    """
    AI-CORE-BEGIN
    ROLE: A product funded by one business function for the benefit of the selected functions.
    CONTRACT: The system supplies its identity, timestamps and zero or more containers. Deletion
        requires an empty product with no incoming story or other protected reference. Transfer each
        container explicitly to another product in the same boundary or delete it after its own checks.
    INVARIANTS: A refused deletion leaves all links intact. Consuming another system's interface
        neither gives the product ownership of the publisher nor prevents deleting an empty product.
    AI-CORE-END
    """

    id: str = Field(description="The shared identifier of the product and its software system")

    software_system: Annotated[
        Generalization[SoftwareSystemCoreEntity],
        Classifier(variant=SoftwareSystemKindEnumEntity.DIGITAL_PRODUCT),
        Inverse(SoftwareSystemCoreEntity, "kind"),
    ] = Field(description="The Software System this product is a kind of")

    owner: Annotated[
        AssociationOne[UserCoreEntity] | None,
        NoInverse(),
    ] = Field(default=None, description="Optional person responsible for this product, independent of funding")
