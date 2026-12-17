"""Faults 14 and 15. Compare manual decisions with a compatible repair."""

from worker_fixture import queued

from ..operations import intervention
from ..scenario import fresh
from .delivery import backoff, crash_worker, late


async def exercise(root, state):
    async with fresh(root, state, "skip") as (db, conn, _):
        rows = await queued(db, conn, "Unrecoverable", count=2)
        skipped = await intervention(db, conn, rows)
    return {
        14: dict(
            skip=skipped,
            repair=await backoff(root, state),
            before=await late(root, state, "before"),
            after=await late(root, state, "after"),
        ),
        15: await crash_worker(root, state),
    }
