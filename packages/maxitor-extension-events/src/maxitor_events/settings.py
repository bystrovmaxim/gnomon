"""Bounds for the private profile supplied to the events wheel."""

from collections.abc import Mapping

from pydantic import SecretStr

BATCH = "MAXITOR_EVENTS_MAX_BATCH"
RATE = "MAXITOR_EVENTS_MAX_PER_SECOND"
KEEP = "MAXITOR_EVENTS_KEEP_DELIVERED_DAYS"
PENDING = "MAXITOR_EVENTS_PENDING_ALERT_BYTES"
REQUIRED = {
    BATCH,
    RATE,
    KEEP,
    PENDING,
    "MAXITOR_EVENTS_QUEUE_ALERT_DEPTH",
    "MAXITOR_EVENTS_QUEUE_ALERT_SECONDS",
    "MAXITOR_EVENTS_ATTEMPT_ALERT_COUNT",
}


def validate(settings: Mapping[str, str | SecretStr]) -> None:
    """Accept only ASCII decimal inputs within the supported storage and SDK bounds."""
    if set(settings) != REQUIRED:
        raise ValueError("incomplete event settings")
    for key, raw in settings.items():
        if not isinstance(raw, str) or not raw.isascii() or not raw.isdecimal() or len(raw) > 19:
            raise ValueError(f"invalid event setting {key}")
        upper = {BATCH: 100, PENDING: 8 * 1024 * 1024 - 1}.get(key, 2**63 - 1)
        if not (0 if key == KEEP else 1) <= int(raw) <= upper:
            raise ValueError(f"event setting out of range {key}")
