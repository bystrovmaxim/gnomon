"""Validity intervals for plugin_event_offers."""

from schema.plugins.event_tables import history
from schema.plugins.plugin_event_offers import plugin_event_offers

plugin_event_offer_versions = history(plugin_event_offers)
