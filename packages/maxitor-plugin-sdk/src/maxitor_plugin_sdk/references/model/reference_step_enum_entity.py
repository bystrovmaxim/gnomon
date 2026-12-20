"""Closed dictionary of reference step codes."""

from pydantic import Field

from aoa.action_machine.domain import BaseEnumEntity, value
from aoa.action_machine.intents.entity import entity
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain


@entity(description="Reference step recorded by the owner", domain=ReferencesDomain)
class ReferenceStepEnumEntity(BaseEnumEntity):
    is_obsolete: bool = Field(description="Whether new records must stop using the code")

    RESERVE = value(code="reserve", display_name="Reserve", is_obsolete=False)
    CONFIRM = value(code="confirm", display_name="Confirm", is_obsolete=False)
    CANCEL = value(code="cancel", display_name="Cancel", is_obsolete=False)
    RELEASE = value(code="release", display_name="Release", is_obsolete=False)
