"""One transaction-scoped guard per organization, before its ordinary write lock."""

from typing import Any

from maxitor.core.extension_api.delivery import LIFECYCLE_LOCK

__all__ = ["LIFECYCLE_LOCK", "lifecycle_lock"]


async def lifecycle_lock(connection: Any, organization: str, *, exclusive: bool) -> None:
    if not connection.is_in_transaction():
        raise ValueError("organization guard requires an active transaction")
    if exclusive:
        await connection.execute(
            "SELECT pg_advisory_xact_lock($1, hashtext($2::text::uuid::text))", LIFECYCLE_LOCK, organization
        )
    else:
        await connection.execute(
            "SELECT pg_advisory_xact_lock_shared($1, hashtext($2::text::uuid::text))", LIFECYCLE_LOCK, organization
        )
