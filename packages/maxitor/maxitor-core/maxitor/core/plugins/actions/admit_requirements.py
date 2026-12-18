# packages/maxitor/maxitor-core/maxitor/core/plugins/actions/admit_requirements.py
"""One extension decision for marketplace writes, final deployment and the existing Plugins page."""

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from importlib.metadata import version as package_version
from typing import Any, Literal
from uuid import UUID

from maxitor.core.errors import ConflictError, OrganizationNotFoundError
from maxitor.core.extensions.event_intake import EventIntakeController
from maxitor.core.plugins.actions.administrator import administered, lifecycle_store
from maxitor.core.plugins.actions.extension_requirement_schema import ExtensionRequirementSchema
from maxitor.core.plugins.event_inventory import review_inventory
from maxitor.core.plugins.storage.plugin_registry_storage import PluginRegistryStorage
from maxitor.core.plugins.storage.plugins_storage import PluginsStorage
from maxitor_plugin_sdk.compat import extension_refusals, inventory
from maxitor_plugin_sdk.core_target import select_core
from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID
from maxitor_plugin_sdk.extensions.release import Release as ExtensionRelease
from maxitor_plugin_sdk.extensions.requirement import Requirement as ExtensionRequirement

from aoa.action_machine.resources import Connections


async def _requirements(store: PluginsStorage | PluginRegistryStorage, versions: list[str]) -> dict[str, list[ExtensionRequirement]]:
    grouped: dict[str, list[ExtensionRequirement]] = {}
    for row in await store.extension_requirements(versions):
        grouped.setdefault(str(row.plugin_version.id), []).append(
            ExtensionRequirement(row.extension_key, row.version_range)
        )
    return grouped


async def _active(store: PluginsStorage | PluginRegistryStorage) -> dict[str, ExtensionRelease]:
    return inventory(ExtensionRelease(item.extension_key, item.version) for item in await store.active_extensions())


async def display_requirements(
    store: PluginsStorage | PluginRegistryStorage, versions: list[str]
) -> dict[str, list[ExtensionRequirementSchema]]:
    """Read the active projection at most once for all versions on this page."""
    grouped = await _requirements(store, versions)
    if not grouped:
        return {}
    active = await _active(store)
    result: dict[str, list[ExtensionRequirementSchema]] = {}
    for version, requirements in grouped.items():
        issues: dict[str, Literal["extension_missing", "extension_range"]] = {}
        for refusal in extension_refusals(version, requirements, active):
            if refusal.extension and refusal.kind in ("extension_missing", "extension_range"):
                issues[refusal.extension] = refusal.kind
        for item in requirements:
            release = active.get(item.extension)
            result.setdefault(version, []).append(
                ExtensionRequirementSchema(
                    extension=item.extension,
                    version=item.versions,
                    installed_version=release.version if release else None,
                    status=issues.get(item.extension, "compatible"),
                )
            )
    return result


async def admit(store: PluginsStorage | PluginRegistryStorage, version: dict[str, Any], *, journal_transition: bool = False) -> None:
    """Check only the requested version. The caller already holds the deployment guard."""
    key = version["version_id"]
    needed = (await _requirements(store, [key])).get(key, [])
    label = f"{version['passport_id']} {version['version']}"
    active = await _active(store)
    issues = extension_refusals(label, needed, active, inventory_name="active")
    source = "active"
    if not issues:
        source = "selected"
        try:
            candidate = store.selected_extensions()
        except (ValueError, OSError, RuntimeError):
            candidate = None
        selected = inventory(candidate or ())
        issues = extension_refusals(label, needed, selected, inventory_name=source)
        missing = active.keys() - selected.keys()
        if missing and not issues:
            identity = min(missing)
            raise ConflictError(
                "extension_missing",
                extension=identity,
                range=None,
                installed_version=None,
                inventory=source,
                retryable=True,
                detail=f"selected release for {identity} is missing or unreadable",
            )
    if issues:
        first = issues[0]
        raise ConflictError(
            first.kind,
            extension=first.extension,
            range=first.required,
            installed_version=first.actual,
            inventory=source,
            retryable=source == "selected",
            detail=first.message if first.actual else f"{source}: {first.message}",
        )

    if version["passport_id"] == JOURNAL_ID and (
        not journal_transition or not any(item.extension == "events" for item in needed)
    ):
        raise ConflictError("journal_approval", detail=f"{label}: separate journal approval required")
    if any(item.extension == "events" for item in needed):
        try:
            rows = await store.event_inventory()
            review_inventory(rows, select_core(package_version("maxitor")), version_id=key)
            reviewed = next(row for row in rows if row["version_id"] == key)
            if reviewed["sha256"] != version.get("sha256", reviewed["sha256"]):
                raise ValueError(f"{label}: reviewed wheel digest changed")
            if reviewed["passport_id"] == JOURNAL_ID and not json.loads(reviewed["declarations"]).get("journal"):
                raise ConflictError("journal_approval", detail=f"{label}: separate journal approval required")
        except (ValueError, LookupError) as error:
            raise ConflictError("event_contract", detail=str(error)) from None


@asynccontextmanager
async def lifecycle(
    connections: Connections, code: str, account_id: str
) -> AsyncIterator[tuple[dict[str, Any], datetime]]:
    """Authorize again after taking the organization lock, then hold both locks through commit."""
    store = lifecycle_store(connections)
    await store.begin()
    try:
        await store.deployment_guard()
        identity = (await administered(connections, code, account_id))["id"]
        await store.lifecycle_guard(identity, exclusive=True)
        when = await store.organization_lock(identity)
        organization = await administered(connections, code, account_id)
        if organization["id"] != identity:
            raise OrganizationNotFoundError("not_found")
        yield organization, when
        await store.commit()
    except BaseException:
        await store.rollback()
        raise


async def check_pending(
    store: PluginsStorage | PluginRegistryStorage,
    intake: EventIntakeController,
    organization: UUID,
    subscriber: str,
    since: datetime,
    target: str,
    grant: UUID | None,
) -> dict[str, int]:
    """The installer owns the exclusive lifecycle guard. The extension retains all pending data."""
    if subscriber == JOURNAL_ID and grant is None:
        raise ConflictError("journal_approval", detail="Approval required for the exact replacement wheel")
    rules = tuple(json.dumps(rule.declaration()) for rule in await store.event_rules(target, None))
    return await intake.incompatible(organization, subscriber, rules, subscriber == JOURNAL_ID, grant, since)
