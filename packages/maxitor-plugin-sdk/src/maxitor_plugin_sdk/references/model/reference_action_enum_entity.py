"""Closed dictionary of consumer action codes."""

from pydantic import Field

from aoa.action_machine.domain import BaseEnumEntity, value
from aoa.action_machine.intents.entity import entity
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain


@entity(description="Reference action recorded by the consumer", domain=ReferencesDomain)
class ReferenceActionEnumEntity(BaseEnumEntity):
    is_obsolete: bool = Field(description="Whether new records must stop using the code")

    ATTACH = value(code="attach", display_name="Attach", is_obsolete=False)
    REPLACE = value(code="replace", display_name="Replace", is_obsolete=False)
    DETACH = value(code="detach", display_name="Detach", is_obsolete=False)
