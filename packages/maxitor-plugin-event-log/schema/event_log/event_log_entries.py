"""One reviewed event summary per original event in this organization."""

from sqlalchemy import UUID, BigInteger, Column, DateTime, Index, MetaData, PrimaryKeyConstraint, Table, Text

event_log_entries = Table(
    "event_log_entries",
    MetaData(schema="event_log"),
    Column("id", UUID, nullable=False, comment="The row."),
    Column("organization_id", UUID, nullable=False, comment="The organization the row belongs to."),
    Column("queue_position", BigInteger, nullable=False, comment="Position in the organization queue."),
    Column("written_at", DateTime(timezone=True), nullable=False, comment="Original source time."),
    Column("writer_key", Text, nullable=False, comment="Core or stable plugin id."),
    Column("event_name", Text, nullable=False, comment="Original event type."),
    Column("channel_code", Text, nullable=False, comment="Original channel."),
    Column("level_code", Text, nullable=False, comment="Original level."),
    Column("item_id", UUID, nullable=True, comment="Reviewed Notes item identifier."),
    Column("old_title", Text, nullable=True, comment="Original Notes title before a rename."),
    Column("title", Text, nullable=True, comment="Original Notes title after the change."),
    Column("created_at", DateTime(timezone=True), nullable=False, comment="When the row was created."),
    Column("updated_at", DateTime(timezone=True), nullable=True, comment="When the row last changed; NULL if never."),
    PrimaryKeyConstraint("organization_id", "id", name="event_log_entries_pk"),
    Index("event_log_entries_i1", "organization_id", "queue_position"),
    comment="One reviewed event summary per original event in this organization.",
)
