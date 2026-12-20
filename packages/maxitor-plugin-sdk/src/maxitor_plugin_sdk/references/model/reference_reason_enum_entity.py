"""Closed dictionary of reference reason codes."""

from pydantic import Field

from aoa.action_machine.domain import BaseEnumEntity, value
from aoa.action_machine.intents.entity import entity
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain


@entity(description="Reference reason recorded by the owner", domain=ReferencesDomain)
class ReferenceReasonEnumEntity(BaseEnumEntity):
    is_obsolete: bool = Field(description="Whether new records must stop using the code")

    ABANDONED = value(code="abandoned", display_name="Abandoned", is_obsolete=False)
    INTERRUPTED = value(code="interrupted", display_name="Interrupted", is_obsolete=False)
    CANCELLED = value(code="cancelled", display_name="Cancelled", is_obsolete=False)
