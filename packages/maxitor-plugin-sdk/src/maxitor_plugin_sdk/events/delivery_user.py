"""Verified service principal at one organization receiver."""

from aoa.action_machine.context import UserInfo


class DeliveryUser(UserInfo):
    organization: str
    organization_id: str
    receiver: str
