"""Assemble the Maxitor concept in dependency order.

Within each domain, reciprocal links use postponed annotations. Resolve those
links once both ends exist, then let the storages register their ownership.
"""

from importlib import import_module
from pkgutil import iter_modules

import storage

# Keep Container before the system and its specializations to avoid recursive
# model rebuilding (bystrovmaxim/aoa#415).
# isort: off
from domains.organization.organization_core_entity import OrganizationCoreEntity
from domains.organization.user_core_entity import UserCoreEntity
from domains.organization.boundary_core_entity import BoundaryCoreEntity
from domains.backbone.business_area_core_entity import BusinessAreaCoreEntity
from domains.landscape.container_core_entity import ContainerCoreEntity
from domains.landscape.interface_core_entity import InterfaceCoreEntity
from domains.landscape.software_system_core_entity import SoftwareSystemCoreEntity
from domains.landscape.digital_product_spec_entity import DigitalProductSpecEntity
from domains.landscape.external_system_spec_entity import ExternalSystemSpecEntity
from domains.story_map.story_map_core_entity import StoryMapCoreEntity
from domains.story_map.story_map_stage_core_entity import StoryMapStageCoreEntity
from domains.story_map.release_slice_core_entity import ReleaseSliceCoreEntity
from domains.story_map.initiative_core_entity import InitiativeCoreEntity
from domains.story_map.user_story_core_entity import UserStoryCoreEntity
from domains.story_map.plan_step_core_entity import PlanStepCoreEntity
# isort: on

_entities = (
    OrganizationCoreEntity,
    UserCoreEntity,
    BoundaryCoreEntity,
    BusinessAreaCoreEntity,
    ContainerCoreEntity,
    InterfaceCoreEntity,
    SoftwareSystemCoreEntity,
    DigitalProductSpecEntity,
    ExternalSystemSpecEntity,
    StoryMapCoreEntity,
    StoryMapStageCoreEntity,
    ReleaseSliceCoreEntity,
    InitiativeCoreEntity,
    UserStoryCoreEntity,
    PlanStepCoreEntity,
)
_types = {entity.__name__: entity for entity in _entities}
for entity in _entities:
    entity.model_rebuild(_types_namespace=_types)

_modules = iter_modules(storage.__path__, prefix=f"{storage.__name__}.")
for module in sorted(_modules, key=lambda item: item.name):
    import_module(module.name)
