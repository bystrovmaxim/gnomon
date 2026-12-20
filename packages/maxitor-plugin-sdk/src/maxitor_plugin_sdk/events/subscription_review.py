"""Immutable compatibility evidence. A result never authorizes a delivery."""

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True, slots=True)
class SubscriptionReview:
    """One optional declaration checked against exactly one provider build or an absent catalog entry."""

    ordinal: int
    writer: str
    receiver: str
    status: Literal["pending", "incompatible", "compatible"]
    reason: str
    version: str = ""
    digest: str = ""
    matches: tuple[tuple[str, str, str], ...] = ()

    @property
    def message(self) -> str:
        source = f"{self.writer} {self.version}" if self.version else self.writer
        reason = f" — {self.reason}" if self.reason else ""
        return f"events.receives[{self.ordinal}] {source} → {self.receiver} · {self.status}{reason}"
