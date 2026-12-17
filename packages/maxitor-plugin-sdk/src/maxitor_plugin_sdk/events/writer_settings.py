"""Settings for an active event writer. A disabled process constructs none of these."""

import os
import re
from dataclasses import dataclass, field
from typing import Self


def positive(setting: str, default: int) -> int:
    raw = os.environ.get(setting, str(default))
    if not re.fullmatch("[1-9][0-9]*", raw):
        raise ValueError(f"{setting} must be a positive decimal integer")
    return int(raw)


@dataclass(frozen=True)
class WriterSettings:
    owner: str
    base_url: str
    service_key: str = field(repr=False)

    def __post_init__(self) -> None:
        if not self.owner or not self.service_key or len(self.service_key) > 200:
            raise ValueError("invalid event writer identity")

    @classmethod
    def plugin(cls, producer: str, version: str) -> Self | None:
        """Only the runner supplies a deployment and release identity to an enabled backend."""
        deployment = os.environ.get("MAXITOR_EVENTS_DEPLOYMENT")
        if deployment is None:
            return None
        if not re.fullmatch("[0-9a-f]{64}", deployment):
            raise ValueError("invalid writer deployment")
        return cls(
            f"{producer}/{version}/{deployment}",
            os.environ["MAXITOR_GATEWAY_URL"], os.environ["MAXITOR_PLUGIN_SERVICE_KEY"],
        )
