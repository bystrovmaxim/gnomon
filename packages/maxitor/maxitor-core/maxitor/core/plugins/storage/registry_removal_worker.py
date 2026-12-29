"""Claim and verify one installation, then delete bounded batches on the same registry connection."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from typing import TYPE_CHECKING, Any
from uuid import UUID

from maxitor.core.datamodel.plugins.removal_table_core_entity import RemovalTableCoreEntity
from maxitor.core.plugins.entities import (
    OrganizationPluginCoreEntity,
    PluginCoreEntity,
)
from maxitor.core.plugins.removal_target import RemovalTarget
from maxitor.core.schemas import identifier

if TYPE_CHECKING:
    from maxitor.core.plugins.storage.plugin_registry_storage import PluginRegistryStorage


async def removal_candidates(store: PluginRegistryStorage) -> list[OrganizationPluginCoreEntity]:
    """List unfinished work without a claim or a durable polling cursor."""
    rows = await store._fetch(
        """SELECT id::text,organization_id::text,plugin_id::text,plugin_version_id::text
           FROM organization_plugin WHERE state='removing' ORDER BY updated_at,id""", (),
    )
    return [OrganizationPluginCoreEntity.partial(**row) for row in rows]


async def removal_passports(store: PluginRegistryStorage, plugins: tuple[UUID, ...]) -> list[PluginCoreEntity]:
    rows = await store._fetch(
        "SELECT id::text,passport_id FROM plugin WHERE id=ANY($1::uuid[])", (plugins,),
    )
    return [PluginCoreEntity.partial(**row) for row in rows]


@asynccontextmanager
async def removal_claim(store: PluginRegistryStorage, organization: UUID, plugin: UUID) -> AsyncIterator[PluginRegistryStorage | None]:
    """Use an unpooled per-call connection. Its session, not a row, owns the pair across commits."""
    if store._pool is not None or store._worker_backend is not None:
        raise ValueError("removal requires a dedicated connection")
    await store.open()
    conn = store._require_connection()
    if conn.is_in_transaction():
        raise ValueError("removal cannot inherit an open transaction")
    key = f"plugin-removal:{organization}:{plugin}"
    try:
        await store._execute(f"SET search_path TO {store._schemas.search_path('plugins')}", ())
        if not await store.try_hold(key):
            yield None
            return
        store._worker_backend = (conn.get_server_pid(), key)
        try:
            yield store
        finally:
            store._worker_backend = None
            if not conn.is_closed() and not conn.is_in_transaction() and store._require_connection() is conn:
                await store.release(key, verify=True)
    except BaseException:
        # Close even if cancellation raced the lock acknowledgement or the unlock failed.
        if not conn.is_closed():
            conn.terminate()
        raise


async def verify_worker_claim(store: PluginRegistryStorage) -> None:
    """A live connection alone is insufficient if a session-level hold was released."""
    conn = store._require_connection()
    owner = store._worker_backend
    if not owner or conn.is_closed() or owner[0] != conn.get_server_pid():
        raise ValueError("missing removal claim")
    held = await store._fetchval(
        """SELECT EXISTS (
             SELECT 1 FROM pg_locks WHERE locktype='advisory' AND granted AND mode='ExclusiveLock'
               AND pid=pg_backend_pid() AND database=(SELECT oid FROM pg_database WHERE datname=current_database())
               AND objsubid=1 AND classid::bigint=((hashtext($1)::bigint >> 32) & 4294967295)
               AND objid::bigint=(hashtext($1)::bigint & 4294967295)
           )""", (owner[1],),
    )
    if held is not True:
        raise ValueError("lost removal claim")


@asynccontextmanager
async def claim_transaction(store: PluginRegistryStorage) -> AsyncIterator[None]:
    """Never replace a lost claim by acquiring another connection inside a running job."""
    conn = store._require_connection()
    if conn.is_closed() or conn.is_in_transaction():
        raise ValueError("missing removal claim")
    async with store.transaction():
        await store.verify_worker_claim()
        yield
        if store._require_connection() is not conn:
            raise ValueError("lost removal claim")
        await store.verify_worker_claim()


async def record_removal(
    store: PluginRegistryStorage, target: RemovalTarget, at: datetime, operation: str, *, complete: bool = False,
) -> None:
    """Write a system version. Only a verified finalization changes state."""
    values: dict[str, Any] = {"updated_at": at}
    if complete:
        values.update(state="removed", reason=None)
    await store.update(
        "organization_plugin",
        {"organization_id": str(target.organization), "id": str(target.installation)},
        values, at, None, operation,
    )


async def lock_removal(store: PluginRegistryStorage, organization: UUID) -> datetime:
    """Acquire the transaction-scoped deployment and organization guards in lifecycle order."""
    await store.deployment_guard(organization=str(organization))
    return await store.organization_lock(str(organization))


def removal_batch_sql(table: RemovalTableCoreEntity) -> str:
    """Bind only the tenant and the limit. The validated catalog supplies the complete key."""
    if not table.namespace or not table.primary_key or table.primary_key[0] != "organization_id":
        raise ValueError("unscoped removal table")
    relation = f"{identifier(table.namespace)}.{identifier(table.id)}"
    keys = tuple(identifier(key) for key in table.primary_key)
    columns = ", ".join(keys)
    predicate = " AND ".join(f"t.{key}=k.{key}" for key in keys)
    return (
        f"WITH keys AS MATERIALIZED (SELECT {columns} FROM {relation} WHERE organization_id=$1 "
        f"ORDER BY {columns} LIMIT $2 FOR UPDATE), "
        f"deleted AS (DELETE FROM {relation} t USING keys k WHERE t.organization_id=$1 AND {predicate} RETURNING 1) "
        "SELECT (SELECT count(*) FROM keys) AS selected, (SELECT count(*) FROM deleted) AS deleted"
    )


async def delete_removal_rows(store: PluginRegistryStorage, organization: UUID, table: RemovalTableCoreEntity, limit: int) -> int:
    """Delete at most one batch inside the installer's current transaction."""
    if limit < 1 or not store._require_connection().is_in_transaction():
        raise ValueError("bounded removal transaction required")
    row = await store._fetchrow(store.removal_batch_sql(table), (organization, limit))
    if not row or row["selected"] != row["deleted"] or not 0 < row["deleted"] <= limit:
        raise ValueError("inconsistent removal count")
    return int(row["deleted"])


async def has_removal_rows(store: PluginRegistryStorage, organization: UUID, table: RemovalTableCoreEntity) -> bool:
    """Check the verified organization-leading index without enumerating rows."""
    relation = f"{identifier(table.namespace)}.{identifier(table.id)}"
    present = await store._fetchval(f"SELECT EXISTS (SELECT 1 FROM {relation} WHERE organization_id=$1)", (organization,))
    if not isinstance(present, bool):
        raise ValueError("incomplete removal probe")
    return present


async def count_removal_rows(store: PluginRegistryStorage, organization: UUID, tables: tuple[RemovalTableCoreEntity, ...]) -> int:
    """Read a complete count from the caller's consistent snapshot. Empty verified sets contribute zero."""
    total = 0
    for table in tables:
        relation = f"{identifier(table.namespace)}.{identifier(table.id)}"
        amount = await store._fetchval(f"SELECT count(*) FROM {relation} WHERE organization_id=$1", (organization,))
        if not isinstance(amount, int) or isinstance(amount, bool) or amount < 0:
            raise ValueError("incomplete removal count")
        total += amount
    return total
