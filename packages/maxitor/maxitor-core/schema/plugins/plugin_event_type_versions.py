"""Validity intervals for plugin_event_types."""

from schema.plugins.event_tables import history
from schema.plugins.plugin_event_types import plugin_event_types

plugin_event_type_versions = history(plugin_event_types)
