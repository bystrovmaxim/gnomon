from __future__ import annotations

from typing import TYPE_CHECKING, Annotated

from pydantic import Field

from aoa.action_machine.domain import BaseSpecEntity, Classifier, Generalization, Inverse
from aoa.action_machine.intents.entity import entity

from .landscape_domain import LandscapeDomain
from .software_system_kind_enum_entity import SoftwareSystemKindEnumEntity

if TYPE_CHECKING:
    from .software_system_core_entity import SoftwareSystemCoreEntity


@entity(
    description="An external system owns exactly one entry container. Delete the pair together only when neither has incoming dependencies.",
    domain=LandscapeDomain,
)
class ExternalSystemSpecEntity(BaseSpecEntity):
    """
    AI-CORE-BEGIN
    ROLE: A partner system, for example a bank, represented separately in each boundary that uses it.
    CONTRACT: The system supplies the identity, timestamps and one entry container. Its responsible
        function manages the integration. Other containers reach it through the entry's interfaces.
    INVARIANTS: The entry cannot be transferred or deleted separately. A dependency on either
        record blocks deletion of both, preserving their links. Otherwise remove both in one operation.
    AI-CORE-END
    """

    id: str = Field(description="The shared identifier of the external system and its software system")

    software_system: Annotated[
        Generalization[SoftwareSystemCoreEntity],
        Classifier(variant=SoftwareSystemKindEnumEntity.EXTERNAL_SYSTEM),
        Inverse(SoftwareSystemCoreEntity, "kind"),
    ] = Field(description="The Software System this external system is a kind of")
