"""Validity intervals for plugin_event_levels."""

from schema.plugins.event_tables import history
from schema.plugins.plugin_event_levels import plugin_event_levels

plugin_event_level_versions = history(plugin_event_levels)
