"""Compile the plugin registry in dependency order, including read-only code projections."""

from collections.abc import Callable

from schema.plugins.channel_codes import CODES as CHANNELS
from schema.plugins.channel_codes import channel_codes
from schema.plugins.level_codes import CODES as LEVELS
from schema.plugins.level_codes import level_codes
from schema.plugins.organization_journal_grant_versions import organization_journal_grant_versions
from schema.plugins.organization_journal_grants import organization_journal_grants
from schema.plugins.plugin_event_capture_versions import plugin_event_capture_versions
from schema.plugins.plugin_event_captures import plugin_event_captures
from schema.plugins.plugin_event_channel_versions import plugin_event_channel_versions
from schema.plugins.plugin_event_channels import plugin_event_channels
from schema.plugins.plugin_event_journal_versions import plugin_event_journal_versions
from schema.plugins.plugin_event_journals import plugin_event_journals
from schema.plugins.plugin_event_level_versions import plugin_event_level_versions
from schema.plugins.plugin_event_levels import plugin_event_levels
from schema.plugins.plugin_event_name_versions import plugin_event_name_versions
from schema.plugins.plugin_event_names import plugin_event_names
from schema.plugins.plugin_event_offer_versions import plugin_event_offer_versions
from schema.plugins.plugin_event_offers import plugin_event_offers
from schema.plugins.plugin_event_subscription_versions import plugin_event_subscription_versions
from schema.plugins.plugin_event_subscriptions import plugin_event_subscriptions
from schema.plugins.plugin_event_type_versions import plugin_event_type_versions
from schema.plugins.plugin_event_types import plugin_event_types
from sqlalchemy import Table

TABLES = (
    plugin_event_types,
    plugin_event_offers,
    plugin_event_subscriptions,
    plugin_event_names,
    plugin_event_channels,
    plugin_event_levels,
    plugin_event_captures,
    plugin_event_journals,
    organization_journal_grants,
)
HISTORIES = (
    plugin_event_type_versions,
    plugin_event_offer_versions,
    plugin_event_subscription_versions,
    plugin_event_name_versions,
    plugin_event_channel_versions,
    plugin_event_level_versions,
    plugin_event_capture_versions,
    plugin_event_journal_versions,
    organization_journal_grant_versions,
)


def registry_ddl(compile_table: Callable[[Table], str]) -> str:
    parts = []
    for dictionary, codes in ((channel_codes, CHANNELS), (level_codes, LEVELS)):
        parts.append(compile_table(dictionary))
        rows = ",\n".join(f"    ('{code}', '{code.title()}', false, CURRENT_TIMESTAMP, NULL)" for code in codes)
        parts.append(
            f"INSERT INTO {dictionary.name} (code, display_name, is_obsolete, created_at, updated_at) VALUES\n{rows};\n"
        )
    for current, period in zip(TABLES, HISTORIES, strict=True):
        parts.extend((compile_table(current), compile_table(period)))
    parts.append("GRANT SELECT ON channel_codes, level_codes TO maxitor_installer;\n")
    for current, period in zip(TABLES, HISTORIES, strict=True):
        if current is not organization_journal_grants:
            parts.append(f"GRANT SELECT, INSERT ON {current.name}, {period.name} TO maxitor_installer;\n")
    return "\n".join(parts)
