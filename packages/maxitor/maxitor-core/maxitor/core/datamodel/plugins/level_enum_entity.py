"""Closed event level vocabulary."""

from maxitor.core.plugins.plugins_domain import PluginsDomain
from pydantic import Field

from aoa.action_machine.domain import BaseEnumEntity, value
from aoa.action_machine.intents.entity import entity


@entity(description="Closed event level dictionary.", domain=PluginsDomain)
class LevelEnumEntity(BaseEnumEntity):
    is_obsolete: bool = Field(description="Whether new declarations must stop using this code.")

    INFO = value(code="info", display_name="Info", is_obsolete=False)
    WARNING = value(code="warning", display_name="Warning", is_obsolete=False)
    CRITICAL = value(code="critical", display_name="Critical", is_obsolete=False)
