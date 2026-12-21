"""Narrow SQL operations bound to the plugin's existing write connection."""

from typing import cast
from uuid import UUID

from aoa.action_machine.intents.entities import entities
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.resources.postgres import PostgresStorage
from aoa.action_machine.resources.sql.sql_storage_wrapper import SqlStorageWrapper
from maxitor_plugin_sdk.core_functions import PLUGIN_WRITE_SELECTION_SQL
from maxitor_plugin_sdk.installation_selection_core_entity import InstallationSelectionCoreEntity

WRITE = "installation_write"


@meta(description="Acquire the core's organization lock and read the selection on the caller's transaction")
@entities(InstallationSelectionCoreEntity)
class InstallationWriteStorageWrapper(SqlStorageWrapper):
    @classmethod
    def get_wrapper_class(cls) -> type["InstallationWriteStorageWrapper"]:
        return cls

    async def lock_write_selection(self: SqlStorageWrapper, organization: UUID) -> tuple[InstallationSelectionCoreEntity, ...]:
        return await cast("InstallationWriteStorage", self._connection_manager).lock_write_selection(organization)


@meta(description="Read the current deployment selection through the core's functions")
@entities(InstallationSelectionCoreEntity)
class InstallationWriteStorage(PostgresStorage):
    @classmethod
    def get_wrapper_class(cls) -> type[InstallationWriteStorageWrapper]:
        return InstallationWriteStorageWrapper

    async def lock_write_selection(self: PostgresStorage, organization: UUID) -> tuple[InstallationSelectionCoreEntity, ...]:
        """The statement that waits for the lock may have an older snapshot than the next one."""
        if not self._in_transaction:
            raise RuntimeError("installation admission requires an active write transaction")
        # Match change_time's transaction lock without advancing the organization clock on a replay.
        await self._fetchval("SELECT pg_advisory_xact_lock(hashtext('organization:' || $1::uuid::text))", (organization,))
        rows = await self._fetch(PLUGIN_WRITE_SELECTION_SQL, (organization,))
        return tuple(InstallationSelectionCoreEntity(
            organization_id=organization, id=row["installation_id"], release_id=row["release_id"], state=row["state"], enabled_since=row["enabled_since"],
        ) for row in rows)
