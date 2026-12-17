"""Transport alarms use an independent sink and contain only stable codes and ids."""

import asyncio
import logging
from collections import Counter
from typing import Any


class WriterHealth:
    """The sender reports failures without generating recursive AOA events."""

    def __init__(self) -> None:
        self.changed = asyncio.Event()
        self.revision = 0
        self.reported = 0
        self.counts: Counter[str] = Counter()
        self.last_code: str | None = None

    def alarm(self, code: str, event_id: str = "", reason: str = "") -> None:
        self.counts[code] += 1
        self.last_code = code
        self.revision += 1
        self.changed.set()
        logging.getLogger(__name__).error("events %s %s %s", code, event_id, reason)

    def sample(self) -> dict[str, Any]:
        return {"failures": dict(self.counts), "last_error": self.last_code}
