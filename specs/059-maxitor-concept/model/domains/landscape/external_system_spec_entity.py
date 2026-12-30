from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Annotated

from pydantic import Field

from aoa.action_machine.domain import AssociationOne, BaseSpecEntity, Classifier, Generalization, Inverse
from aoa.action_machine.intents.entity import entity

from .landscape_domain import LandscapeDomain
from .software_system_kind_enum_entity import SoftwareSystemKindEnumEntity

if TYPE_CHECKING:
    from .container_core_entity import ContainerCoreEntity
    from .software_system_core_entity import SoftwareSystemCoreEntity


@entity(
    description="A kind of Software System: anything we integrate with that lies beyond the boundary's edge",
    domain=LandscapeDomain,
)
class ExternalSystemSpecEntity(BaseSpecEntity):
    """
    AI-CORE-BEGIN
    ROLE: A system on the boundary's edge: the systems of partners, banks, the state. Needed at C1.
    CONTRACT: Has exactly one container — its entry point. At C2 and below that container takes part
        instead of the system: our containers use its interfaces.
    INVARIANTS: The same external system on the boundary of two boundaries is recorded in each
        separately, because boundaries are isolated from each other.
    AI-CORE-END
    """

    id: str = Field(description="External system id; the same as its Software System's")

    software_system: Annotated[
        Generalization[SoftwareSystemCoreEntity],
        Classifier(variant=SoftwareSystemKindEnumEntity.EXTERNAL_SYSTEM),
        Inverse(SoftwareSystemCoreEntity, "kind"),
    ] = Field(description="The Software System this external system is a kind of")

    container: Annotated[
        AssociationOne[ContainerCoreEntity],
        Inverse(ContainerCoreEntity, "external_system"),
    ] = Field(description="The external system's only container — its entry point")

    created_at: datetime = Field(description="When the record was created")
    updated_at: datetime | None = Field(
        default=None, description="When the record last changed; empty if it has not changed yet"
    )
