"""Number of distinct accepted invitations delivered per organization."""

from sqlalchemy import UUID, BigInteger, Column, DateTime, MetaData, PrimaryKeyConstraint, Table

accepted_invitation_counts = Table(
    "accepted_invitation_counts",
    MetaData(schema="notes"),
    Column("id", UUID, nullable=False, comment="The row."),
    Column("organization_id", UUID, nullable=False, comment="The organization the row belongs to."),
    Column("accepted_count", BigInteger, nullable=False, comment="Number of distinct acceptances."),
    Column("created_at", DateTime(timezone=True), nullable=False, comment="When the row was created."),
    Column("updated_at", DateTime(timezone=True), nullable=True, comment="When the row last changed; NULL if never."),
    PrimaryKeyConstraint("organization_id", "id", name="accepted_invitation_counts_pk"),
    comment="Number of distinct accepted invitations delivered per organization.",
)
