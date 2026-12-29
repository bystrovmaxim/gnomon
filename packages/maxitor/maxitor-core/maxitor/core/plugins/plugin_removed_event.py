"""The installer verified absence in every accepted deployment."""

from pydantic import Field

from aoa.action_machine.model.base_event import BaseEvent


class PluginRemovedEvent(BaseEvent):
    """The installer verified absence in every accepted deployment."""

    organization_id: str = Field(description="Organization that owned the installation")
    installation_id: str = Field(description="Exact installation recorded in the registry")
    passport_id: str = Field(description="Plugin passport identity")
    occurred_at: str = Field(description="UTC operation time in the installation history")
