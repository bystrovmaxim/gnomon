from __future__ import annotations

from domains.backbone.business_area_core_entity import BusinessAreaCoreEntity

from aoa.action_machine.intents.entities import entities
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.resources import BaseStorage


@meta(description="Stores the business functions of a boundary")
@entities(BusinessAreaCoreEntity)
class BackboneStorage(BaseStorage):
    """Stores the business functions of a boundary."""
