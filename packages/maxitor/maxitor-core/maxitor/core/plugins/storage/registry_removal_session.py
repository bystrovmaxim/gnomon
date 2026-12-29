"""Pin admission locks to the same backend across private inspection and acceptance."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID

from maxitor.core.storage.deployment_guard import DEPLOYMENT_LOCK
from maxitor.core.storage.organization_lifecycle_guard import LIFECYCLE_LOCK

if TYPE_CHECKING:
    from maxitor.core.plugins.storage.plugin_registry_storage import PluginRegistryStorage


def removal_pid(store: PluginRegistryStorage) -> int:
    """Reject a pooled or replaced backend before the private inspection starts."""
    owner = store._removal_owner
    if not owner or store._require_connection().get_server_pid() != owner[3]:
        raise ValueError("unbound removal backend")
    return owner[3]


@asynccontextmanager
async def removal_session(
    store: PluginRegistryStorage, organization: UUID, operation: UUID, installations: tuple[UUID, ...], *, timeout: float = 4,
) -> AsyncIterator[PluginRegistryStorage]:
    """Pin one fresh, unpooled session across private reads and the final transaction."""
    if not store._removal_dsn or len(set(installations)) != len(installations) or store._removal_owner:
        raise ValueError("invalid removal binding")
    keys = tuple(sorted(installations))
    session = type(store)(
        connection_params=store._removal_dsn, schemas=store._schemas, selection_link=store._selection_link,
    )
    identities = [f"admission:{organization}:{key}" for key in keys]
    identities.append(f"removal:{organization}:{operation}")
    try:
        async with asyncio.timeout(timeout):
            await session.open()
            conn = session._require_connection()
            await conn.execute(f"SET search_path TO {store._schemas.search_path('plugins')}")
            await conn.execute("SELECT pg_advisory_lock_shared($1,$2)", *DEPLOYMENT_LOCK)
            await conn.execute("SELECT pg_advisory_lock($1,hashtext($2))", LIFECYCLE_LOCK, str(organization))
            for identity in identities:
                await conn.execute("SELECT pg_advisory_lock(hashtextextended($1,0))", identity)
            session._removal_owner = (organization, operation, keys, conn.get_server_pid())
        try:
            yield session
        finally:
            session._removal_owner = None
            if not conn.is_closed() and not conn.is_in_transaction():
                for identity in reversed(identities):
                    await conn.execute("SELECT pg_advisory_unlock(hashtextextended($1,0))", identity)
                await conn.execute("SELECT pg_advisory_unlock($1,hashtext($2))", LIFECYCLE_LOCK, str(organization))
                await conn.execute("SELECT pg_advisory_unlock_shared($1,$2)", *DEPLOYMENT_LOCK)
    finally:
        # Closing the dedicated backend also releases a partial acquisition on timeout.
        await session.close()


async def verify_removal_guards(
    store: PluginRegistryStorage, organization: UUID, operation: UUID, installations: tuple[UUID, ...], pid: int,
) -> None:
    """Check all caller-owned keys on this database before admitting an irreversible transition."""
    identities = [f"admission:{organization}:{key}" for key in installations]
    identities.append(f"removal:{organization}:{operation}")
    verified = await store._fetchval(
        """WITH held AS (
             SELECT classid::bigint AS hi,objid::bigint AS lo,objsubid,mode FROM pg_locks
             WHERE pid=$6 AND locktype='advisory' AND granted
               AND database=(SELECT oid FROM pg_database WHERE datname=current_database())
           )
           SELECT EXISTS(SELECT FROM held WHERE objsubid=2 AND hi=$1 AND lo=$2 AND mode='ShareLock')
             AND EXISTS(SELECT FROM held WHERE objsubid=2 AND hi=$3 AND lo=(hashtext($4)::bigint & 4294967295)
                         AND mode='ExclusiveLock')
             AND NOT EXISTS (
               SELECT FROM unnest($5::text[]) k WHERE NOT EXISTS (
                 SELECT FROM held WHERE objsubid=1 AND mode='ExclusiveLock'
                   AND hi=((hashtextextended(k,0) >> 32) & 4294967295)
                   AND lo=(hashtextextended(k,0) & 4294967295)))""",
        (*DEPLOYMENT_LOCK, LIFECYCLE_LOCK, str(organization), identities, pid),
    )
    if not verified:
        raise ValueError("lost removal guards")


@asynccontextmanager
async def removal_transaction(
    store: PluginRegistryStorage, organization: UUID, operation: UUID, installations: tuple[UUID, ...], *, timeout: float = 4,
) -> AsyncIterator[datetime]:
    """Recheck the session locks and acquire the ordinary organization write lock last."""
    if store._removal_owner != (organization, operation, tuple(sorted(installations)), store.removal_pid):
        raise ValueError("changed removal participants")
    conn = store._require_connection()
    if conn.is_in_transaction():
        raise ValueError("nested removal transaction")
    async with store.transaction():
        async with asyncio.timeout(timeout):
            await store.verify_removal_guards(organization, operation, installations, store.removal_pid)
            changed = await store.organization_lock(str(organization))
        yield changed
        if store._require_connection() is not conn or store.removal_pid != conn.get_server_pid():
            raise ValueError("changed removal backend")
