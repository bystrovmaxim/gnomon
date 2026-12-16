# packages/maxitor/maxitor-core/maxitor/core/extensions/compatibility.py
"""Evaluate installed versions under the same database guard as release selection and startup."""

from importlib.metadata import version
from typing import Any

from maxitor.core.plugins.event_inventory import inventory_sql, review_inventory
from maxitor.core.schemas import CoreSchemas, identifier
from maxitor_plugin_sdk.compat import extension_refusals, inventory
from maxitor_plugin_sdk.core_target import CoreTarget, select_core
from maxitor_plugin_sdk.extensions.lock import Entry
from maxitor_plugin_sdk.extensions.release import Release as ExtensionRelease
from maxitor_plugin_sdk.extensions.requirement import Requirement as ExtensionRequirement


async def installed_conflicts(session: Any, schemas: CoreSchemas, entries: tuple[Entry, ...], target: CoreTarget | None = None) -> tuple[str, ...]:
    """Keep each organization's exact version separate, including disabled installations."""
    namespace = identifier(schemas.plugins)
    rows = await session.fetch(
        f"SELECT op.organization_id, p.passport_id, v.version, r.extension_key, r.version_range"
        f" FROM {namespace}.organization_plugin op"
        f" JOIN {namespace}.plugin_version v ON v.id = op.plugin_version_id"
        f" JOIN {namespace}.plugin p ON p.id = v.plugin_id"
        f" JOIN {namespace}.plugin_extension_requirements r ON r.plugin_version_id = v.id"
        " WHERE op.state IN ('enabled', 'disabled')"
        " ORDER BY op.organization_id, p.passport_id, v.version, r.extension_key"
    )
    requirements: dict[tuple[str, str, str], list[ExtensionRequirement]] = {}
    for row in rows:
        key = str(row["organization_id"]), row["passport_id"], row["version"]
        requirements.setdefault(key, []).append(ExtensionRequirement(row["extension_key"], row["version_range"]))
    releases = inventory(ExtensionRelease(item.id, item.version) for item in entries)
    issues = tuple(
        f"organization {org}, {issue.message}"
        for (org, plugin, version), needed in requirements.items()
        for issue in extension_refusals(f"{plugin} {version}", needed, releases, inventory_name="proposed")
    )
    if not issues and any(row["extension_key"] == "events" for row in rows):
        try:
            review_inventory(await session.fetch(inventory_sql(namespace)), target or select_core(version("maxitor")))
        except (LookupError, ValueError) as error:
            return (str(error),)
    return issues
