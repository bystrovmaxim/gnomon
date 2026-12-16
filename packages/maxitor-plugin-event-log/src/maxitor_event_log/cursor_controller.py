"""Keep a list continuation inside one approval and one view."""

import hmac
import secrets
from uuid import UUID

from aoa.action_machine.exceptions.access_denied import AccessDenied
from aoa.action_machine.intents.access_control import FORBIDDEN_OBJECT
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.resources import BaseController

CURSORS = "cursors"


@meta(description="Authorize a continuation of a journal list within the current view")
class CursorController(BaseController):
    def __init__(self) -> None:
        self._secret = secrets.token_bytes(32)

    @classmethod
    def get_wrapper_class(cls) -> None:
        """Nested actions use the same cursor key."""
        return None

    def issue(self, org: UUID, grant: str, at: str | None, position: int) -> str:
        message = f"{org}/{grant}/{at}/{position}".encode()
        return f"{position}.{hmac.digest(self._secret, message, 'sha256').hex()}"

    def read(self, org: UUID, grant: str, at: str | None, cursor: str | None) -> int | None:
        if cursor is None:
            return None
        key = cursor.partition(".")[0]
        if cursor.isascii() and key.isdecimal() and len(key) <= 19:
            if hmac.compare_digest(cursor, self.issue(org, grant, at, int(key))):
                return int(key)
        raise AccessDenied(FORBIDDEN_OBJECT)
