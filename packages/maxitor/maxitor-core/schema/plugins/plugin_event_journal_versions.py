"""Validity intervals for plugin_event_journals."""

from schema.plugins.event_tables import history
from schema.plugins.plugin_event_journals import plugin_event_journals

plugin_event_journal_versions = history(plugin_event_journals)
