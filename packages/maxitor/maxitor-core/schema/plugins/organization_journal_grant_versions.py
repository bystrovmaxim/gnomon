"""Validity intervals for organization_journal_grants."""

from schema.plugins.event_tables import history
from schema.plugins.organization_journal_grants import organization_journal_grants

organization_journal_grant_versions = history(organization_journal_grants)
