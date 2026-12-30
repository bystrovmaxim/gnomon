from __future__ import annotations

from aoa.action_machine.domain import BaseEnumEntity, value
from aoa.action_machine.intents.entity import entity

from .landscape_domain import LandscapeDomain


@entity(description="Software System kinds: a digital product or an external system", domain=LandscapeDomain)
class SoftwareSystemKindEnumEntity(BaseEnumEntity):
    """The dictionary of kinds the Software System specialization axis takes its codes from."""

    DIGITAL_PRODUCT = value(code="digital_product", display_name="Digital product")
    EXTERNAL_SYSTEM = value(code="external_system", display_name="External system")
