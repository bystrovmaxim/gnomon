"""Frozen storage evidence for each release of a departing installation."""

from schema.plugins.event_tables import installation, record, version
from sqlalchemy import UUID, Column, ForeignKeyConstraint, Index, Text

plugin_removal_scopes = record(
    "plugin_removal_scopes",
    "A verified release included at removal acceptance.",
    Column("organization_id", UUID, nullable=False, comment="Organization component of the installation key."),
    Column("organization_plugin_id", UUID, nullable=False, comment="Installation whose removal was accepted."),
    Column("plugin_version_id", UUID, nullable=False, comment="Distinct release used by this installation."),
    Column("wheel_digest", Text, nullable=False, comment="Digest of the reviewed wheel."),
    Column("layout_digest", Text, nullable=False, comment="Digest of the verified physical storage layout."),
    ForeignKeyConstraint(
        ["organization_id", "organization_plugin_id"], [installation.c.organization_id, installation.c.id],
        name="plugin_removal_installation", onupdate="NO ACTION", ondelete="NO ACTION",
        comment="Bind removal to the same organization and installation.",
    ),
    ForeignKeyConstraint(
        ["plugin_version_id"], [version.c.id], name="plugin_removal_release",
        onupdate="NO ACTION", ondelete="NO ACTION", comment="Retain the exact reviewed release.",
    ),
    Index(
        "plugin_removal_membership", "organization_id", "organization_plugin_id", "plugin_version_id", unique=True,
        info={"description": "Include a release once even after a rollback."},
    ),
    Index(
        "plugin_removal_by_release", "plugin_version_id",
        info={"description": "Find accepted installations using a specific release."},
    ),
)
plugin_removal_scopes.primary_key.name = "plugin_removal_scope_pk"
plugin_removal_scopes.primary_key.comment = "Identify one immutable release record."

GRANTS = """REVOKE UPDATE, DELETE, TRUNCATE ON plugin_removal_scopes FROM CURRENT_USER;
GRANT SELECT ON plugin_removal_scopes TO maxitor_installer;"""
