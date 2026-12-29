"""Bind a marketplace review to the same tab as the subsequent write authorization."""

from aoa.action_machine.context.user_info import UserInfo


class TabAccount(UserInfo):
    review_tab: str = ""
    review_revision: int = -1
