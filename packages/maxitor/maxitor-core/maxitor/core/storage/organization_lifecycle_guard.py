"""One transaction-scoped guard per organization, before its ordinary write lock."""

from typing import Any


async def lifecycle_lock(connection: Any, organization: str, *, exclusive: bool) -> None:
    if not connection.is_in_transaction():
        raise ValueError("organization guard requires an active transaction")
    if exclusive:
        await connection.execute(
            "SELECT pg_advisory_xact_lock($1, hashtext($2::text::uuid::text))", 0x45564E54, organization
        )
    else:
        await connection.execute(
            "SELECT pg_advisory_xact_lock_shared($1, hashtext($2::text::uuid::text))", 0x45564E54, organization
        )
