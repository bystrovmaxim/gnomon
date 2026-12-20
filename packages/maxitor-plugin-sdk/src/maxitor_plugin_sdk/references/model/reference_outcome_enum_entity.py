"""Closed dictionary of reference outcome codes."""

from pydantic import Field

from aoa.action_machine.domain import BaseEnumEntity, value
from aoa.action_machine.intents.entity import entity
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain


@entity(description="Reference outcome recorded by the owner", domain=ReferencesDomain)
class ReferenceOutcomeEnumEntity(BaseEnumEntity):
    is_obsolete: bool = Field(description="Whether new records must stop using the code")

    RESERVED = value(code="reserved", display_name="Reserved", is_obsolete=False)
    CONFIRMED = value(code="confirmed", display_name="Confirmed", is_obsolete=False)
    CANCELLED = value(code="cancelled", display_name="Cancelled", is_obsolete=False)
    RELEASED = value(code="released", display_name="Released", is_obsolete=False)
    REFUSED = value(code="refused", display_name="Refused", is_obsolete=False)
