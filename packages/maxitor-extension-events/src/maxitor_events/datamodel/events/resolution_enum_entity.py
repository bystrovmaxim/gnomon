"""Closed event resolution vocabulary."""

from maxitor_events.events_domain import EventsDomain
from pydantic import Field

from aoa.action_machine.domain import BaseEnumEntity, value
from aoa.action_machine.intents.entity import entity


@entity(description="Closed event resolution dictionary.", domain=EventsDomain)
class ResolutionEnumEntity(BaseEnumEntity):
    is_obsolete: bool = Field(description="Whether new records must stop using this code.")

    DELIVERED = value(code="delivered", display_name="Delivered", is_obsolete=False)
    SKIPPED = value(code="skipped", display_name="Skipped", is_obsolete=False)
    REVOKED = value(code="revoked", display_name="Access revoked", is_obsolete=False)
    INELIGIBLE = value(code="ineligible", display_name="Ineligible", is_obsolete=False)
