"""Closed event channel vocabulary."""

from maxitor.core.plugins.plugins_domain import PluginsDomain
from pydantic import Field

from aoa.action_machine.domain import BaseEnumEntity, value
from aoa.action_machine.intents.entity import entity


@entity(description="Closed event channel dictionary.", domain=PluginsDomain)
class ChannelEnumEntity(BaseEnumEntity):
    is_obsolete: bool = Field(description="Whether new declarations must stop using this code.")

    DEBUG = value(code="debug", display_name="Debug", is_obsolete=False)
    BUSINESS = value(code="business", display_name="Business", is_obsolete=False)
    SECURITY = value(code="security", display_name="Security", is_obsolete=False)
    COMPLIANCE = value(code="compliance", display_name="Compliance", is_obsolete=False)
    ERROR = value(code="error", display_name="Error", is_obsolete=False)
