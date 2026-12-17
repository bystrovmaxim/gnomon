"""Validity intervals for plugin_event_names."""

from schema.plugins.event_tables import history
from schema.plugins.plugin_event_names import plugin_event_names

plugin_event_name_versions = history(plugin_event_names)
