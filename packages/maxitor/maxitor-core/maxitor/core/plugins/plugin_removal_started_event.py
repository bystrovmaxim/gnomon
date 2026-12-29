"""An administrator committed the installation cutoff."""

from pydantic import Field

from aoa.action_machine.model.base_event import BaseEvent


class PluginRemovalStartedEvent(BaseEvent):
    """An administrator committed the installation cutoff."""

    organization_id: str = Field(description="Organization that owned the installation")
    installation_id: str = Field(description="Exact installation recorded in the registry")
    passport_id: str = Field(description="Plugin passport identity")
    occurred_at: str = Field(description="UTC operation time in the installation history")
    account_id: str = Field(description="Administrator who accepted the removal")
