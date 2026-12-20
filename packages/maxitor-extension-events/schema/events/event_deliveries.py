"""One immutable projected event in a subscriber queue."""

from collections.abc import Iterable

from events.channel_codes import channel_codes
from events.event_acceptances import event_acceptances
from events.event_queues import event_queues
from events.level_codes import level_codes
from events.resolution_codes import CODES, resolution_codes
from sqlalchemy import (
    UUID,
    BigInteger,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    MetaData,
    Table,
    Text,
    UniqueConstraint,
    text,
)

PERIOD_CHECKS = {
    "delivery_resolution": f"resolution_code IN {CODES}",
    "delivery_scope": "optional_period_id IS NULL OR grant_generation IS NULL",
    "delivery_revocation": "resolution_code <> 'revoked' OR optional_period_id IS NOT NULL",
    "delivery_attempt": "resolution_code IS NULL OR attempt_id IS NULL",
}


def deliveries(checks: Iterable[tuple[str | None, str]]) -> Table:
    """Declare the partitioned queue and its resolution constraints in storage order."""
    return Table(
        "event_deliveries",
        MetaData(schema="ext_events"),
        Column("id", UUID, primary_key=True, nullable=False, comment="Stable identity assigned before insertion."),
        Column(
            "accepted_day", Date, primary_key=True, nullable=False, comment="UTC acceptance date and partition key."
        ),
        Column(
            "event_acceptance_id",
            UUID,
            ForeignKey(event_acceptances.c.id),
            nullable=False,
            comment="Permanent source acceptance.",
        ),
        Column("event_queue_id", UUID, ForeignKey(event_queues.c.id), nullable=False, comment="Destination queue."),
        Column("position", BigInteger, nullable=False, comment="Immutable position in that queue."),
        Column(
            "enabled_since",
            DateTime(timezone=True),
            nullable=False,
            comment="Inclusive beginning of the eligible installation period.",
        ),
        Column("writer_release", Text, nullable=False, comment="Verified source release."),
        Column("event_name", Text, nullable=False, comment="Source event type."),
        Column("channel_code", Text, ForeignKey(channel_codes.c.code), nullable=False, comment="Original channel."),
        Column("level_code", Text, ForeignKey(level_codes.c.code), nullable=False, comment="Original severity."),
        Column("written_at", DateTime(timezone=True), nullable=False, comment="Time at the source."),
        Column("receiver", Text, nullable=False, comment="Reviewed receiver path."),
        Column("envelope_kind", Text, nullable=False, comment="Selected input contract."),
        Column("body", Text, nullable=False, comment="Sanitized immutable input for this subscriber."),
        Column("grant_generation", UUID, nullable=True, comment="Approval generation. NULL for ordinary delivery."),
        Column("attempts", BigInteger, nullable=False, comment="Number of attempts."),
        Column("next_attempt_at", DateTime(timezone=True), nullable=False, comment="Earliest next attempt."),
        Column("last_error_code", Text, nullable=True, comment="Last failed attempt code. NULL before a failure."),
        Column("resolved_at", DateTime(timezone=True), nullable=True, comment="Resolution time. NULL while pending."),
        Column(
            "resolution_code",
            Text,
            ForeignKey(resolution_codes.c.code),
            nullable=True,
            comment="Disposition. NULL while pending.",
        ),
        Column("created_at", DateTime(timezone=True), nullable=False, comment="Creation time of this record."),
        Column(
            "updated_at",
            DateTime(timezone=True),
            nullable=True,
            comment="Last change time. NULL until the first update.",
        ),
        UniqueConstraint("event_queue_id", "position", "accepted_day"),
        UniqueConstraint("event_queue_id", "event_acceptance_id", "accepted_day"),
        CheckConstraint("position >= 1 AND attempts >= 0"),
        CheckConstraint("envelope_kind IN ('named', 'any', 'journal')"),
        CheckConstraint("(envelope_kind = 'journal') = (grant_generation IS NOT NULL)"),
        CheckConstraint("(resolved_at IS NULL) = (resolution_code IS NULL)"),
        *(CheckConstraint(condition, name=name) for name, condition in checks),
        Index("event_pending_positions", "event_queue_id", "position", postgresql_where=text("resolved_at IS NULL")),
        Index("event_due_heads", "next_attempt_at", "event_queue_id", postgresql_where=text("resolved_at IS NULL")),
        postgresql_partition_by="RANGE (accepted_day)",
        comment="One immutable projected event in a subscriber queue.",
    )


event_deliveries = deliveries(PERIOD_CHECKS.items())
event_deliveries.append_column(
    Column(
        "optional_period_id",
        UUID,
        nullable=True,
        comment="Optional coverage identity. NULL for required, core and journal copies.",
    )
)
event_deliveries.append_column(
    Column(
        "attempt_id",
        UUID,
        nullable=True,
        comment="Outstanding dispatch identity. NULL when no attempt awaits settlement.",
    )
)
event_deliveries.append_column(
    Column(
        "last_failed_delivery_at",
        DateTime(timezone=True),
        nullable=True,
        comment="Time of a failed send. NULL without evidence of a send failure.",
    )
)
Index(
    "event_pending_periods",
    event_deliveries.c.event_queue_id,
    event_deliveries.c.optional_period_id,
    event_deliveries.c.position,
    postgresql_where=text("resolution_code IS NULL AND optional_period_id IS NOT NULL"),
)
