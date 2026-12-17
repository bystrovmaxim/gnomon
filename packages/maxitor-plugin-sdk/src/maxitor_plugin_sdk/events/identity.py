"""Generate the time and the random UUIDv7 together on Python 3.12."""

from datetime import UTC, datetime
from secrets import randbits
from time import time_ns
from uuid import UUID


def identity(now_ns: int | None = None) -> tuple[str, str]:
    """Submission order takes precedence over timestamps, even across equal or decreasing wall clock readings."""
    ns = time_ns() if now_ns is None else now_ns
    seconds, nanos = divmod(ns, 1_000_000_000)
    instant = datetime.fromtimestamp(seconds, UTC).replace(microsecond=nanos // 1000)
    bits = (ns // 1_000_000) << 80 | 7 << 76 | randbits(12) << 64 | 2 << 62 | randbits(62)
    return str(UUID(int=bits)), instant.isoformat(timespec="microseconds").replace("+00:00", "Z")
