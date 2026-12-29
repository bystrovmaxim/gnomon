"""Verify installation ownership and retain the accepted scope independently of the worker."""

from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import UUID

from maxitor.core.plugins.entities import (
    OrganizationPluginCoreEntity,
    OrganizationPluginLifecycle,
    PluginRemovalScopeCoreEntity,
)

from aoa.action_machine.domain import AssociationOne

if TYPE_CHECKING:
    from maxitor.core.plugins.storage.plugin_registry_storage import PluginRegistryStorage


async def preceding_installations(
    store: PluginRegistryStorage, organization: UUID, plugin: str, installation: UUID
) -> list[OrganizationPluginCoreEntity]:
    """Include prior removals, failed Drops and any competing owner for the exact organization."""
    rows = await store._fetch(
        """SELECT id::text,state,created_at,updated_at FROM organization_plugin
           WHERE organization_id=$1 AND plugin_id=$2::text::uuid AND id<>$3 ORDER BY created_at,id""",
        (organization, plugin, installation),
    )
    return [
        OrganizationPluginCoreEntity.partial(
            id=row["id"], state=OrganizationPluginLifecycle(row["state"]),
            created_at=row["created_at"], updated_at=row["updated_at"],
        )
        for row in rows
    ]


async def removal_installation(
    store: PluginRegistryStorage, organization: UUID, installation: UUID
) -> OrganizationPluginCoreEntity | None:
    """Resolve the exact installation, including disabled, in-progress and historical rows."""
    row = await store._fetchrow(
        """SELECT id::text,organization_id::text,plugin_id::text,plugin_version_id::text,
                  state,installed_by::text,created_at,updated_at
           FROM organization_plugin WHERE organization_id=$1 AND id=$2""",
        (organization, installation),
    )
    if row is None:
        return None
    return OrganizationPluginCoreEntity.partial(
        id=row["id"], organization_id=row["organization_id"], plugin_id=row["plugin_id"],
        plugin_version_id=row["plugin_version_id"], state=OrganizationPluginLifecycle(row["state"]),
        installed_by=row["installed_by"], created_at=row["created_at"], updated_at=row["updated_at"],
    )


async def installation_intervals(
    store: PluginRegistryStorage, organization: UUID, installation: UUID
) -> list[OrganizationPluginCoreEntity]:
    """Keep every interval, including repeated selections of the same release."""
    rows = await store._fetch(
        """SELECT id::text,organization_id::text,plugin_id::text,plugin_version_id::text,state,
                  installed_by::text,created_at,updated_at,valid_from_at,valid_to_at,operation,author_id::text
           FROM organization_plugin_versions
           WHERE organization_id=$1 AND id=$2 ORDER BY valid_from_at""",
        (organization, installation),
    )
    return [
        OrganizationPluginCoreEntity.partial(
            id=row["id"], organization_id=row["organization_id"], plugin_id=row["plugin_id"],
            plugin_version_id=row["plugin_version_id"], state=OrganizationPluginLifecycle(row["state"]),
            installed_by=row["installed_by"], created_at=row["created_at"], updated_at=row["updated_at"],
            valid_from_at=row["valid_from_at"], valid_to_at=row["valid_to_at"], operation=row["operation"],
            author=AssociationOne(id=row["author_id"]) if row["author_id"] is not None else None,
        )
        for row in rows
    ]


async def removal_scopes(
    store: PluginRegistryStorage, organization: UUID, installation: UUID
) -> list[PluginRemovalScopeCoreEntity]:
    """Return the accepted set separately from the mutable marketplace selection."""
    rows = await store._fetch(
        """SELECT id,organization_id,organization_plugin_id,plugin_version_id,
                  wheel_digest,layout_digest,created_at,updated_at
           FROM plugin_removal_scopes WHERE organization_id=$1 AND organization_plugin_id=$2
           ORDER BY plugin_version_id""",
        (organization, installation),
    )
    return [
        PluginRemovalScopeCoreEntity(
            id=row["id"], organization_id=row["organization_id"],
            installation=AssociationOne(id=str(row["organization_plugin_id"])),
            plugin_version=AssociationOne(id=str(row["plugin_version_id"])),
            wheel_digest=row["wheel_digest"], layout_digest=row["layout_digest"],
            created_at=row["created_at"], updated_at=row["updated_at"],
        )
        for row in rows
    ]


async def insert_removal_scope(store: PluginRegistryStorage, scope: PluginRemovalScopeCoreEntity) -> None:
    """Append one verified release on the caller's acceptance transaction."""
    await store._execute(
        """INSERT INTO plugin_removal_scopes
              (id,organization_id,organization_plugin_id,plugin_version_id,wheel_digest,layout_digest,created_at)
           VALUES ($1,$2,$3,$4,$5,$6,$7)""",
        (scope.id, scope.organization_id, UUID(str(scope.installation.id)), UUID(str(scope.plugin_version.id)),
         scope.wheel_digest, scope.layout_digest, scope.created_at),
    )
