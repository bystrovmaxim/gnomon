"""Current core approval of a direct peer during a controlled version change."""

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class PeerApproval:
    """Private evidence without the grant record or the administrator's identity."""

    organization: str
    installation: str
    version: str
    digest: str
    generation: UUID
