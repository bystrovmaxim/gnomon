"""Validity intervals for plugin_event_channels."""

from schema.plugins.event_tables import history
from schema.plugins.plugin_event_channels import plugin_event_channels

plugin_event_channel_versions = history(plugin_event_channels)
