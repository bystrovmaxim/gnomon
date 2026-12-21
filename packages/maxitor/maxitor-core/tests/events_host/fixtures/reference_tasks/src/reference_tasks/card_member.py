"""A gateway-verified user. Never serialize the original credential."""

from maxitor_plugin_sdk.installation_authority import InstallationAuthority
from pydantic import Field, SecretStr

from aoa.action_machine.context import UserInfo


class CardMember(UserInfo):
    organization: str
    installation: InstallationAuthority | None
    credential: SecretStr = Field(repr=False, exclude=True)
    delegated: bool = False
