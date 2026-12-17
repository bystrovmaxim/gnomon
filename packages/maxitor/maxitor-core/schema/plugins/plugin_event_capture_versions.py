"""Validity intervals for plugin_event_captures."""

from schema.plugins.event_tables import history
from schema.plugins.plugin_event_captures import plugin_event_captures

plugin_event_capture_versions = history(plugin_event_captures)
