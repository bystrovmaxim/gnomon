"""One immutable installer discovery result. Every transaction verifies it again."""

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class RemovalTarget:
    organization: UUID
    plugin: UUID
    installation: UUID
    release: UUID
    passport_id: str
