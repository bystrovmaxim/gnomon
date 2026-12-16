"""The short-lived result of checking one administrator request."""

from aoa.action_machine.context import UserInfo


class JournalUser(UserInfo):
    organization_id: str
    grant: str
    gaps: tuple[str, ...]
