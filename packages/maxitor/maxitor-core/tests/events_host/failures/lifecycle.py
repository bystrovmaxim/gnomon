"""Faults 16 to 18. Version handover, physical recovery and independent worker restart."""

import json

from tests.test_event_handover import (
    test_compatible_switch_checks_every_backlogged_input_and_preserves_history as switch_reader,
)
from tests.test_event_handover import (
    test_last_write_and_stale_completion as pause_writer,
)
from tests.test_event_handover import (
    test_writer_requires_a_core_confirmation_but_no_live_subscriber as switch_writer,
)
from worker_fixture import queued

from .. import installation
from ..scenario import delivered, fresh, registry, submit


async def handover(root, state):
    await pause_writer()
    report = {}
    for role, switch in (("writer", switch_writer), ("reader", switch_reader)):
        async with fresh(root, state, "switch-" + role) as (db, conn, _):
            await switch(db)
            result = await conn.fetch("""SELECT a.id::text, d.position, d.resolution_code
                FROM event_acceptances a JOIN event_deliveries d ON a.id=d.event_acceptance_id ORDER BY d.position""")
            assert [r["position"] for r in result] == list(range(1, len(result) + 1))
            ids = [r["id"] for r in result]
            assert len(set(ids)) == len(ids) == (1 if role == "writer" else 3)
            if role == "writer":
                await delivered(db, ids)
            else:
                assert all(r["resolution_code"] == "delivered" for r in result)
                assert not await conn.fetchval("SELECT has_table_privilege('app','reader_2_0_0.effects','SELECT')")
            report[role] = dict(ids=ids, positions=[r["position"] for r in result])
    return report


async def restore(root, state):
    async with fresh(root, state, "restore") as (db, conn, child):

        def inside(*args):
            installation.docker("exec", installation.verify(child, "db"), *args)

        rows = await queued(db, conn, "Backup", count=1)
        inside("pg_dump", "-U", "postgres", "-Fc", "-f", "/tmp/events.dump", "postgres")
        later = [registry.offered("Backup"), registry.offered("Backup")]
        await submit(db, later)
        inside("createdb", "-U", "postgres", "recovered")
        inside("pg_restore", "--exit-on-error", "-U", "postgres", "-d", "recovered", "/tmp/events.dump")
        recovered = {
            role: uri.rsplit("/", 1)[0] + "/recovered" if role != "package" else uri for role, uri in db.items()
        }
        reader = await registry.observer(recovered)
        try:
            saved = await reader.fetch("SELECT id::text FROM event_submissions ORDER BY position")
            assert [r[0] for r in saved] == [rows[0]["id"]]
            await submit(recovered, [*rows, later[0]])
            expected = [r["id"] for r in [*rows, *later]]
            seen = await delivered(recovered, expected[:2])
            assert not await reader.fetchval("SELECT 1 FROM event_submissions WHERE id=$1", expected[2])
            return dict(expected=expected, actual=seen, replayed=expected[1], gap=expected[2])
        finally:
            await reader.close()


async def exercise(root, state):
    versions = await handover(root, state)
    backup = await restore(root, state)
    restart = json.loads(installation.agent(state, "restart"))
    assert restart["web"] == 200 and restart["decision"] == [0, "ineligible"]
    return {16: versions, 17: backup, 18: restart}
