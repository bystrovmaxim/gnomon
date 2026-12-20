"""A refusal with no domain content or consumer identities."""


class ReferenceRefusalError(Exception):
    def __init__(self, reason: str, status: int, target_locator: str | None = None) -> None:
        super().__init__(reason)
        self.reason = reason
        self.status = status
        self.target_locator = target_locator
