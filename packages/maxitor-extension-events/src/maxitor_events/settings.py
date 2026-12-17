"""Bounds for the private profile supplied to the events wheel."""

from collections.abc import Mapping

from pydantic import SecretStr

BATCH = "MAXITOR_EVENTS_MAX_BATCH"
RATE = "MAXITOR_EVENTS_MAX_PER_SECOND"
KEEP = "MAXITOR_EVENTS_KEEP_DELIVERED_DAYS"
PENDING = "MAXITOR_EVENTS_PENDING_ALERT_BYTES"
BIGINT = 2**63 - 1
BOUNDS = {
    BATCH: (1, 100),
    RATE: (1, BIGINT),
    KEEP: (0, BIGINT),
    PENDING: (1, 8 * 1024 * 1024 - 1),
    "MAXITOR_EVENTS_QUEUE_ALERT_DEPTH": (1, BIGINT),
    "MAXITOR_EVENTS_QUEUE_ALERT_SECONDS": (1, BIGINT),
    "MAXITOR_EVENTS_ATTEMPT_ALERT_COUNT": (1, BIGINT),
}


def validate(settings: Mapping[str, str | SecretStr]) -> None:
    """Accept only ASCII decimal inputs within the supported storage and SDK bounds."""
    if settings.keys() != BOUNDS.keys():
        raise ValueError("incomplete event settings")
    for key, raw in settings.items():
        if not isinstance(raw, str) or not raw.isascii() or not raw.isdecimal() or len(raw) > 19:
            raise ValueError(f"invalid event setting {key}")
        lower, upper = BOUNDS[key]
        if not lower <= int(raw) <= upper:
            raise ValueError(f"event setting out of range {key}")
