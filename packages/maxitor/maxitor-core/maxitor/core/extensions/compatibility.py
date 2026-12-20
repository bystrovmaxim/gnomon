# packages/maxitor/maxitor-core/maxitor/core/extensions/compatibility.py
"""Evaluate installed versions under the same database guard as release selection and startup."""

from importlib.metadata import version
from typing import Any

from maxitor.core.errors import ConflictError
from maxitor.core.plugins.actions.check_event_inventory_action import CheckEventInventoryAction, EventInventoryParams
from maxitor.core.plugins.installer_role import InstallerRole
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY
from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import PluginRegistryStorageWrapper
from maxitor.core.schemas import CoreSchemas, identifier
from maxitor_plugin_sdk.compat import extension_refusals, inventory
from maxitor_plugin_sdk.core_target import CoreTarget, select_core
from maxitor_plugin_sdk.extensions.lock import Entry
from maxitor_plugin_sdk.extensions.release import Release as ExtensionRelease
from maxitor_plugin_sdk.extensions.requirement import Requirement as ExtensionRequirement

from aoa.action_machine.context.context import Context
from aoa.action_machine.context.user_info import UserInfo
from aoa.action_machine.graph.node_graph_coordinator_factory import create_node_graph_coordinator
from aoa.action_machine.runtime.action_product_machine import ActionProductMachine


async def installed_conflicts(session: Any, schemas: CoreSchemas, entries: tuple[Entry, ...], target: CoreTarget | None = None) -> tuple[str, ...]:
    """Keep each organization's exact version separate, including disabled installations."""
    namespace = identifier(schemas.plugins)
    rows = await session.fetch(
        f"SELECT op.organization_id, v.id::text AS version_id, p.passport_id, v.version, r.extension_key, r.version_range"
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
            selected = target or select_core(version("maxitor"))
            machine = ActionProductMachine(graph_coordinator=create_node_graph_coordinator())
            await machine.run(
                Context(user=UserInfo(user_id="plugin-installer", roles=(InstallerRole,))),
                CheckEventInventoryAction(),
                EventInventoryParams(
                    installed_ids=tuple(sorted({row["version_id"] for row in rows if row["extension_key"] == "events"})),
                    proposed_events=next((item.version for item in entries if item.id == "events"), None),
                    core_version=selected.passport.version,
                    core_writer=selected.writer,
                ),
                {REGISTRY: PluginRegistryStorageWrapper.for_setup(session, schemas)},
            )
        except ConflictError as error:
            return (str(error.details["detail"]),)
        except (LookupError, ValueError) as error:
            return (str(error),)
    return issues
