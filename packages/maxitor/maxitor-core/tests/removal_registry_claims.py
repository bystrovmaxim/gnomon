"""Arrange competing PostgreSQL claims and interrupt them at known SQL boundaries."""

import asyncio
from contextlib import asynccontextmanager
from itertools import pairwise

import asyncpg
import pytest
from maxitor.core.plugins.storage.plugin_registry_storage import PluginRegistryStorage
from maxitor.core.plugins.storage.wheel_storage import WHEELS_CONNECTION_KEY

from aoa.action_machine.exceptions.handle_error import HandleError
from tests.removal_registry_fixtures import accept_batches, batch_releases, batch_rows


async def worker_history(core, target):
    return await core.fetch(
        """SELECT operation,author_id,valid_from_at,valid_to_at,state
           FROM organization_plugin_versions WHERE organization_id=$1 AND id=$2 AND state IN ('removing','removed')
           ORDER BY valid_from_at""", target.organization, target.installation,
    )


async def prepare_workers(core, installer, store, machine, connections, alpha, beta):
    """Two live organizations share both releases, including their keys. Give each a separately accepted scope."""
    from dataclasses import replace

    target, requester, _ = await batch_releases(core, store, connections[WHEELS_CONNECTION_KEY], alpha, beta)
    other = await core.fetchval("SELECT id FROM organization_plugin WHERE organization_id=$1 AND plugin_id=$2", beta, target.plugin)
    peer = replace(target, installation=other, organization=beta)
    version = """INSERT INTO user_versions
                 (organization_id,id,account_id,name,is_admin,status,created_at,updated_at,operation,valid_from_at)
                 SELECT organization_id,id,account_id,name,is_admin,status,created_at,updated_at,'Fixture',coalesce(updated_at,created_at)
                 FROM "user" WHERE account_id=$1"""
    await core.execute(version, requester)
    await batch_rows(installer, alpha, beta, revisions=5, sizes=(1, 1))
    tables = await accept_batches(core, store, machine, connections, target, requester)
    assert await accept_batches(core, store, machine, connections, peer, requester) == tables
    # The current display name must not replace the historical requester's.
    async with core.transaction():
        await core.execute("UPDATE user_versions SET valid_to_at=now() WHERE account_id=$1", requester)
        await core.execute("""UPDATE "user" SET name='Renamed', updated_at=now() WHERE account_id=$1""", requester)
        await core.execute(version, requester)
    # Test-only barriers on the registry, leaving the reviewed plugin schemas intact.
    await core.execute(
        f"""CREATE FUNCTION pause_removal_history() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF NEW.organization_id='{alpha}'::uuid THEN
                    IF NEW.operation='RemovalPickup' THEN
                        PERFORM pg_advisory_xact_lock(94045,1);
                    ELSIF NEW.operation='CompletePluginRemovalAction' THEN
                        PERFORM pg_advisory_xact_lock(94045,2);
                    END IF;
                END IF;
                RETURN NEW;
            END $$;
            CREATE TRIGGER pause_removal BEFORE INSERT ON organization_plugin_versions
                FOR EACH ROW EXECUTE FUNCTION pause_removal_history()"""
    )
    return target, peer, tables, requester


@asynccontextmanager
async def interrupted_worker(admin, blocker, target, run, stage):
    """Wait for this fixture's installer to block at an exact SQL boundary. Disconnect that session alone."""
    async with blocker.transaction():
        if stage == "batch":
            assert await blocker.fetchval(
                """SELECT 1 FROM notes_0_4_0.note_versions
                   WHERE organization_id=$1 AND valid_from_at=timestamptz '2023-01-01 00:00:04 UTC' FOR UPDATE""",
                target.organization,
            )
        else:
            barrier = {"pickup": 1, "completion": 2}[stage]
            await blocker.execute("SELECT pg_advisory_xact_lock(94045,$1)", barrier)
        task = asyncio.create_task(run(target))
        try:
            async with asyncio.timeout(12):
                while True:
                    if task.done():
                        pytest.fail(f"worker stopped before {stage}: {await task}")
                    sessions = await admin.fetch(
                        """SELECT pid FROM pg_stat_activity WHERE usename='maxitor_installer' AND datname=current_database()
                           AND $1=ANY(pg_blocking_pids(pid))""", blocker.get_server_pid(),
                    )
                    if sessions:
                        break
                    await asyncio.sleep(0.01)
            (row,) = sessions
            yield
            assert await admin.fetchval("SELECT pg_terminate_backend($1,5000)", row["pid"])
            with pytest.raises((ConnectionError, HandleError, asyncpg.PostgresError, asyncpg.InterfaceError)):
                await asyncio.wait_for(task, 4)
        finally:
            if not task.done():
                task.cancel()
            await asyncio.gather(task, return_exceptions=True)


async def completed_worker(core, viewer, target, requester, takeovers):
    """Compare the durable transitions with the historical installation shown to the administrator."""
    history = await worker_history(core, target)
    expected = ["RemovePluginAction", "RemovalPickup", *(["RemovalTakeover"] * takeovers), "CompletePluginRemovalAction"]
    assert [row["operation"] for row in history] == expected
    assert history[0]["author_id"] == requester and all(row["author_id"] is None for row in history[1:])
    assert all(left["valid_to_at"] == right["valid_from_at"] for left, right in pairwise(history))
    assert history[-1]["valid_to_at"] is None and history[-1]["state"] == "removed"
    rows = await viewer.installed(str(target.organization), "")
    (row,) = [item for item in rows if item["row_id"] == str(target.installation)]
    assert row["state"] == "removed" and row["requested_by"] == "Admin"
    assert row["requested_at"] == history[0]["valid_from_at"] and row["completed_at"] == history[-1]["valid_from_at"]
    assert row["resumed"] is bool(takeovers)
    print("history", [(r["operation"], r["valid_from_at"].isoformat()) for r in history])
    return history


async def lost_worker_claim(store, dsn, schemas, target, peer, child):
    """A session that dropped the key must roll back, even with its original backend still alive."""
    claimant = PluginRegistryStorage(connection_params=dsn, schemas=schemas)
    try:
        checked = False
        with pytest.raises(ValueError, match="no longer holds"):
            async with claimant.removal_claim(target.organization, target.plugin) as held:
                assert held is not None
                async with held.claim_transaction():
                    first = await held._fetchval("SELECT pg_backend_pid()")
                async with store.removal_claim(target.organization, target.plugin) as busy:
                    assert busy is None
                async with store.removal_claim(peer.organization, peer.plugin) as independent:
                    assert independent is not None
                    async with independent.claim_transaction():
                        assert await independent._fetchval("SELECT pg_backend_pid()") != first
                with pytest.raises(ValueError):
                    async with held.claim_transaction():
                        assert await held._fetchval("SELECT pg_backend_pid()") == first
                        assert await held.delete_removal_rows(target.organization, child, 1) == 1
                        await held._execute("SELECT pg_advisory_unlock_all()")
                with pytest.raises(ValueError):
                    async with held.claim_transaction():
                        pytest.fail("worker no longer holds the pair")
                checked = True
        assert checked and claimant._require_connection().is_closed()
        async with store.removal_snapshot():
            assert await store.count_removal_rows(target.organization, (child,)) == 1
    finally:
        await claimant.close()
    print("Lost advisory key rolled back the pending deletion and refused the next transaction")
