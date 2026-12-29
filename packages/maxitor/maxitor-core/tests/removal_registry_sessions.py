"""Check departed recipients and concurrent writes against the guarded removal transaction."""

import asyncio
from uuid import uuid4

import pytest
from maxitor.core.extension_api.delivery import DEPLOYMENT_LOCK, LIFECYCLE_LOCK
from maxitor.core.plugins.storage.plugin_registry_storage import PluginRegistryStorage


async def check_recipient_history(dsn, schemas, organization, live, old, current):
    """Distinguish two departed recipients and a fresh installation with the same passport."""
    registry = PluginRegistryStorage(connection_params=dsn, schemas=schemas, rollup=True)
    await registry.open()
    try:
        async with registry.transaction():
            await registry._execute(f"SET LOCAL search_path TO {schemas.search_path('plugins')}")
            await registry._execute(
                """INSERT INTO plugin_event_subscriptions(id,plugin_version_id,ordinal,writer_key,receiver,
                       receiver_schema,any_event,any_channel,any_level,created_at)
                   VALUES(gen_random_uuid(),$1,0,'core','receive','{}',true,true,true,now())""", (current,),
            )
            previous, journal, generation = uuid4(), uuid4(), uuid4()
            started = await registry._fetchval("SELECT now()-interval '10 days'")
            for key in (previous, journal):
                await registry._execute(
                    """INSERT INTO organization_plugin(organization_id,id,plugin_id,plugin_version_id,state,installed_by,created_at)
                       SELECT organization_id,$2,plugin_id,plugin_version_id,'removed',installed_by,$3
                       FROM organization_plugin WHERE id=$1""", (live, key, started),
                )
                await registry._execute(
                    """INSERT INTO organization_plugin_versions(organization_id,id,valid_from_at,valid_to_at,operation,
                           plugin_id,plugin_version_id,state,installed_by,created_at)
                       SELECT o.organization_id,o.id,o.created_at+n*interval '1 day',o.created_at+(n+1)*interval '1 day',
                           'Fixture',o.plugin_id,CASE WHEN n=0 THEN $2::uuid ELSE o.plugin_version_id END,
                           CASE WHEN n<2 THEN 'enabled' ELSE 'removing' END,o.installed_by,o.created_at
                       FROM organization_plugin o CROSS JOIN generate_series(0,2) n WHERE o.id=$1""", (key, old),
                )
            await registry._execute(
                """INSERT INTO organization_journal_grants(id,organization_id,organization_plugin_id,plugin_version_id,
                       approved_by,ended_by,wheel_digest,generation,started_at,ended_at,created_at)
                   SELECT gen_random_uuid(),organization_id,id,plugin_version_id,installed_by,installed_by,repeat('a',64),
                       $2,created_at,created_at+interval '2 days',created_at FROM organization_plugin WHERE id=$1""",
                (journal, generation),
            )
            first, = await registry.removed_event_recipients(None, 1)
            second, = await registry.removed_event_recipients((organization, first[1].id), 1)
            assert not await registry.removed_event_recipients((organization, second[1].id), 1)
            assert {first[1].id, second[1].id} == {previous, journal}
            for org, recipient, plugin in (first, second):
                assert org.id == str(organization) and recipient.since == started and plugin.passport_id == "org.removal"
                if recipient.id == journal:
                    assert recipient.grant.entity.generation == generation
                else:
                    assert not recipient.grant
    finally:
        await registry.close()


async def check_cancelled_session(registry, organization, operation, keys):
    acquired = asyncio.Event()

    async def hold():
        async with registry.removal_session(organization, operation, keys):
            acquired.set()
            await asyncio.Event().wait()

    task = asyncio.create_task(hold())
    await asyncio.wait_for(acquired.wait(), 4)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task


async def check_queued_writes(core, registry, schemas, organization, operation, keys, writers):
    """Queue each writer before commit and drop the reply immediately after commit."""
    installation = keys[0]
    change = f"organization:{organization}"
    selection = f"SELECT installation_id FROM {schemas.organization}.plugin_write_selection($1)"
    # Use the release login to see whether a writer admitted before the barrier can still select its installation.
    attempts = (
        ("attachment", "SELECT pg_advisory_xact_lock_shared(hashtextextended($1,0))",
         (f"admission:{organization}:{installation}",)),
        ("append", "SELECT pg_advisory_xact_lock_shared($1,hashtext($2))", (LIFECYCLE_LOCK, str(organization))),
        ("permission", "SELECT pg_advisory_xact_lock($1,hashtext($2))", (LIFECYCLE_LOCK, str(organization))),
        ("deployment", "SELECT pg_advisory_xact_lock($1,$2)", DEPLOYMENT_LOCK),
        ("ordinary", "SELECT pg_advisory_xact_lock(hashtext($1))", (change,)),
    )
    for writer in writers:
        assert await writer.fetchval(selection, organization) == installation

    async def queued_write(writer, label, query, args):
        async with writer.transaction():
            await writer.execute(query, *args)
            return label, await writer.fetchval(selection, organization)

    with pytest.raises(ConnectionError):
        async with registry.removal_session(organization, operation, keys) as guarded:
            async with guarded.removal_transaction(organization, operation, keys):
                await guarded._execute("UPDATE organization_plugin SET state='removing' WHERE id=$1", (installation,))
                queued = [asyncio.create_task(queued_write(writer, *attempt))
                          for writer, attempt in zip(writers, attempts, strict=True)]
                pids = [writer.get_server_pid() for writer in writers]
                async with asyncio.timeout(4):
                    while await core.fetchval(
                        """SELECT count(DISTINCT pid) FROM pg_locks WHERE locktype='advisory'
                           AND NOT granted AND pid=ANY($1::int[])""", pids,
                    ) != len(writers):
                        assert not any(job.done() for job in queued)
                        await asyncio.sleep(.01)
            raise ConnectionError("lost reply")
    observed = await asyncio.wait_for(asyncio.gather(*queued), 4)
    assert dict(observed) == {label: None for label, _, _ in attempts}
    assert await core.fetchval("SELECT state FROM organization_plugin WHERE id=$1", installation) == "removing"
    await core.execute("UPDATE organization_plugin SET state='enabled' WHERE id=$1", installation)


async def check_session(core, dsn, schemas, organization, other, installation, writers):
    """Use independent backend sessions at each barrier without issuing a deletion."""
    registry = PluginRegistryStorage(connection_params=dsn, schemas=schemas)
    operation, peer = uuid4(), uuid4()
    keys = (installation, peer)
    change = f"organization:{organization}"
    # A busy writer must time out acquisition and drop all earlier locks.
    async with core.transaction():
        await core.execute("SELECT pg_advisory_xact_lock_shared(hashtextextended($1,0))",
                           f"admission:{organization}:{max(keys)}")
        with pytest.raises(TimeoutError):
            async with registry.removal_session(organization, operation, keys, timeout=0.15):
                pytest.fail("admission was still busy")
        assert await core.fetchval("SELECT pg_try_advisory_xact_lock($1,$2)", *DEPLOYMENT_LOCK)

    async with registry.removal_session(organization, operation, keys) as guarded:
        pid = guarded.removal_pid
        assert pid != core.get_server_pid() and not guarded._require_connection().is_in_transaction()
        async with core.transaction():
            assert not await core.fetchval("SELECT pg_try_advisory_xact_lock($1,$2)", *DEPLOYMENT_LOCK)
            assert not await core.fetchval("SELECT pg_try_advisory_xact_lock_shared($1,hashtext($2))",
                                           LIFECYCLE_LOCK, str(organization))
            assert not await core.fetchval("SELECT pg_try_advisory_xact_lock($1,hashtext($2))",
                                           LIFECYCLE_LOCK, str(organization))
            assert await core.fetchval("SELECT pg_try_advisory_xact_lock($1,hashtext($2))",
                                       LIFECYCLE_LOCK, str(other))
            for key in keys:
                assert not await core.fetchval("SELECT pg_try_advisory_xact_lock_shared(hashtextextended($1,0))",
                                               f"admission:{organization}:{key}")
            assert await core.fetchval("SELECT pg_try_advisory_xact_lock(hashtext($1))", change)
        with pytest.raises(ValueError):
            async with guarded.removal_transaction(organization, uuid4(), keys):
                pytest.fail("foreign operation")
        with pytest.raises(RuntimeError, match="rollback"):
            async with guarded.removal_transaction(organization, operation, keys):
                assert guarded.removal_pid == pid and guarded._require_connection().is_in_transaction()
                async with core.transaction():
                    assert not await core.fetchval("SELECT pg_try_advisory_xact_lock(hashtext($1))", change)
                await guarded._execute("UPDATE organization_plugin SET state='removing' WHERE id=$1", (installation,))
                raise RuntimeError("rollback")
        assert await core.fetchval("SELECT state FROM organization_plugin WHERE id=$1", installation) == "enabled"
        await guarded._execute("SELECT pg_advisory_unlock_all()")
        with pytest.raises(ValueError):
            async with guarded.removal_transaction(organization, operation, keys):
                pytest.fail("abandoned locks")

    await check_cancelled_session(registry, organization, operation, keys)
    await check_queued_writes(core, registry, schemas, organization, operation, keys, writers)
