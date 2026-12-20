"""One reviewed organization installation and its precise activation period."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID


@dataclass(frozen=True)
class ReferenceParticipant:
    organization_id: UUID
    installation_id: UUID
    release_id: UUID
    digest: str
    period: datetime
    roles: tuple[Literal["owner", "consumer"], ...]

    def __post_init__(self) -> None:
        if not self.roles or len(set(self.roles)) != len(self.roles) or self.period.tzinfo is None:
            raise ValueError("incomplete reference participant")
        if len(self.digest) != 64 or any(char not in "0123456789abcdef" for char in self.digest):
            raise ValueError("invalid reference release digest")
