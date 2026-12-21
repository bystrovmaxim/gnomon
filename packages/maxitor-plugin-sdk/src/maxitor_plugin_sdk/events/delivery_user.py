"""Verified service principal at one organization receiver."""

from aoa.action_machine.context import UserInfo
from maxitor_plugin_sdk.installation_authority import InstallationAuthority


class DeliveryUser(UserInfo):
    installation: InstallationAuthority | None = None
    organization: str
    organization_id: str
    receiver: str
