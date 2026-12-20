"""A gateway-verified user. Never serialize the original credential."""

from pydantic import Field, SecretStr

from aoa.action_machine.context import UserInfo


class CardMember(UserInfo):
    organization: str
    credential: SecretStr = Field(repr=False, exclude=True)
    delegated: bool = False
