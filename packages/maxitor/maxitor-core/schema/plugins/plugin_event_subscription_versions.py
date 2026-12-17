"""Validity intervals for plugin_event_subscriptions."""

from schema.plugins.event_tables import history
from schema.plugins.plugin_event_subscriptions import plugin_event_subscriptions

plugin_event_subscription_versions = history(plugin_event_subscriptions)
