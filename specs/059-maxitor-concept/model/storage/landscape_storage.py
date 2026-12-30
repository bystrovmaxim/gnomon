from __future__ import annotations

from domains.landscape.container_core_entity import ContainerCoreEntity
from domains.landscape.digital_product_spec_entity import DigitalProductSpecEntity
from domains.landscape.external_system_spec_entity import ExternalSystemSpecEntity
from domains.landscape.interface_core_entity import InterfaceCoreEntity
from domains.landscape.software_system_core_entity import SoftwareSystemCoreEntity
from domains.landscape.software_system_kind_enum_entity import SoftwareSystemKindEnumEntity

from aoa.action_machine.intents.entities import entities
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.resources import BaseStorage


@meta(description="Stores the landscape: Software Systems, containers and interfaces")
@entities(
    ContainerCoreEntity,
    InterfaceCoreEntity,
    SoftwareSystemKindEnumEntity,
    SoftwareSystemCoreEntity,
    DigitalProductSpecEntity,
    ExternalSystemSpecEntity,
)
class LandscapeStorage(BaseStorage):
    """Stores the landscape: Software Systems, containers and interfaces; the design never opens it."""
