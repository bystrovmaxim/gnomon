# packages/maxitor/maxitor-core/maxitor/core/storage/deployment_guard.py
"""One two-integer advisory key, acquired before per-version or organization locks."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import asyncpg

_KEY = (0x4D415849, 0x45585453)  # MAXI / EXTS, disjoint from the single bigint lock namespace.


@asynccontextmanager
async def dedicated(dsn: str, *, exclusive: bool) -> AsyncIterator[Any]:
    """Always close the dedicated session, even if cancellation races with lock acquisition."""
    try:
        connection = await asyncpg.connect(dsn)
    except ValueError:
        raise ValueError("invalid deployment database configuration") from None
    try:
        if exclusive:
            await connection.execute("SELECT pg_advisory_lock($1, $2)", *_KEY)
        try:
            yield connection
        finally:
            if exclusive:
                await connection.execute("SELECT pg_advisory_unlock($1, $2)", *_KEY)
    finally:
        await connection.close()


async def shared(connection: Any) -> None:
    """Call first in a plugin admission transaction. Commit or rollback releases this guard."""
    if not connection.is_in_transaction():
        raise ValueError("deployment admission requires an active transaction")
    await connection.execute("SELECT pg_advisory_xact_lock_shared($1, $2)", *_KEY)
