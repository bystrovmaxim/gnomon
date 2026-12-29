"""Exercise the removal registry with real logins in disposable PostgreSQL 16 clusters."""

import asyncio
import hashlib
import json
import secrets
import sys
from argparse import ArgumentParser
from contextlib import AsyncExitStack, asynccontextmanager
from itertools import pairwise
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import asyncpg
import pytest
from maxitor.core.extension_api.delivery import DEPLOYMENT_LOCK, LIFECYCLE_LOCK
from maxitor.core.migrate import FOLDERS, MIGRATIONS
from maxitor.core.plugins.actions.inspect_removal_scope_action import InspectRemovalScopeParams
from maxitor.core.plugins.actions.plan_removal_batches_action import PlanRemovalBatchesAction, PlanRemovalBatchesParams
from maxitor.core.plugins.core_keys import core_keys
from maxitor.core.plugins.removal_inspection_controller import RemovalInspectionController
from maxitor.core.plugins.scram import scram_verifier
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from maxitor.core.plugins.storage.plugin_runtime_storage import RUNTIME_CONNECTION_KEY, PluginRuntimeStorage
from maxitor.core.plugins.storage.wheel_storage import WHEELS_CONNECTION_KEY, WheelStorage
from maxitor.core.schemas import CoreSchemas
from maxitor.plugin_installer.loop import INSTALLER
from maxitor.plugin_installer.removal_inspection import removal_listener
from maxitor_plugin_sdk.events.machine import EventMachine
from maxitor_plugin_sdk.events.projection import project
from maxitor_plugin_sdk.plugin_schema import parse_plugin_schema, with_receipts, with_references

from aoa.action_machine.exceptions.handle_error import HandleError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.events_host.installation import claim, isolated, local_only
from tests.plugin_wheels import PASSPORT, wheel

BASELINE = "e827482a0d6d22fbf7f13a641eb76f9c4b658962b188dd6eb74c4499ab66a106"
MIGRATION = MIGRATIONS / "plugins/0016_plugin_removal.sql"


async def seed(core):
    """Two releases, a handover, a legacy Drop and an unverified removal in another organization."""
    actor, account, plugin, old, current, alpha, beta, installation, held = (uuid4() for _ in range(9))
    async with core.transaction():
        await core.execute(
            """INSERT INTO account(id,name,email,policy_version,policy_accepted_at,policy_accepted_ip,created_at)
               VALUES($1,'Admin','removal@example.org',1,now(),'127.0.0.1',now())""", account,
        )
        for org, code in ((alpha, "alpha"), (beta, "beta")):
            await core.execute(
                """INSERT INTO organization(id,name,code,created_by,created_at,who_may_invite)
                   VALUES($1,$2,$2,$3,now(),'administrators')""", org, code, account,
            )
            await core.execute(
                """INSERT INTO "user"(organization_id,id,account_id,name,is_admin,status,created_at)
                   VALUES($1,$2,$3,'Admin',true,'active',now())""", org, actor, account,
            )
        await core.execute(
            """INSERT INTO plugin(id,passport_id,name,title,description,state,created_at)
               VALUES($1,'org.removal','removal','Removal','Test','listed',now())""", plugin,
        )
        for release, version, login in ((old, "1.0.0", "plg_old"), (current, "2.0.0", "plg_current")):
            await core.execute(
                """INSERT INTO plugin_version(id,plugin_id,version,purl,sha256,state,created_at,
                                              schema_name,database_user,deployed_at)
                   VALUES($1,$2,$3,'pkg:generic/removal',repeat('a',64),'active',now(),$4,$4,now())""",
                release, plugin, version, login,
            )
        for org, identity, state in ((alpha, uuid4(), "removed"), (alpha, installation, "enabled"), (beta, held, "removing")):
            await core.execute(
                """INSERT INTO organization_plugin(organization_id,id,plugin_id,plugin_version_id,
                                                   state,installed_by,created_at)
                   VALUES($1,$2,$3,$4,$5,$6,now())""", org, identity, plugin, current, state, actor,
            )
        await core.execute(
            """INSERT INTO organization_plugin_versions
               (organization_id,id,valid_from_at,valid_to_at,operation,plugin_id,plugin_version_id,state,installed_by,created_at)
               VALUES ($1,$2,now()-interval '1 hour',now(),'install',$3,$4,'enabled',$6,now()),
                      ($1,$2,now(),NULL,'handover',$3,$5,'enabled',$6,now())""",
            alpha, installation, plugin, old, current, actor,
        )
    return alpha, beta, installation, old, current


async def exercise(cluster, upgrade, *, batch=False, worker=False):
    schemas = CoreSchemas()
    async with AsyncExitStack() as stack:
        async def connect(url):
            connection = await asyncpg.connect(url)
            stack.push_async_callback(connection.close)
            return connection

        admin = await connect(cluster + "/postgres")
        assert 160000 <= int(await admin.fetchval("SHOW server_version_num")) < 170000
        bootstrap = (MIGRATIONS.parent / "bootstrap.sql").read_text()
        urls = {}
        for role in ("core", "installer", "current", "old"):
            login = ("maxitor_" if role in ("core", "installer") else "plg_") + role
            password = secrets.token_hex(24)
            urls[role] = f"postgresql://{login}:{password}@" + cluster.split("@")[1] + "/postgres"
            if role in ("core", "installer"):
                bootstrap = bootstrap.replace(f":'{role}_password'", f"'{password}'")
            else:
                bootstrap += f"\nCREATE ROLE {login} LOGIN PASSWORD '{password}' IN ROLE maxitor_plugin;"
        await admin.execute(bootstrap)
        core = await connect(urls["core"])
        installer = await connect(urls["installer"])
        for conn in (core, installer):
            await conn.execute(f"SET search_path TO {schemas.search_path('plugins')}")
        for folder in FOLDERS:
            for path in sorted((MIGRATIONS / folder).glob("*.sql")):
                if path == MIGRATION:
                    continue
                async with core.transaction():
                    await core.execute(f"SET LOCAL search_path TO {schemas.search_path(folder)}")
                    await core.execute(path.read_text())
        if upgrade:
            keys = await seed(core)
            snapshot = await core.fetch("SELECT * FROM organization_plugin ORDER BY id")
            # The historical bootstrap grants use the original names. Rename the populated 0015 database.
            await admin.execute("ALTER SCHEMA plugins RENAME TO catalog_94")
            await admin.execute("ALTER SCHEMA organization RENAME TO teams_94")
            await admin.execute("ALTER ROLE maxitor_installer SET search_path TO catalog_94,teams_94,extensions")
            schemas = CoreSchemas(plugins="catalog_94", organization="teams_94")
            for conn in (core, installer):
                await conn.execute(f"SET search_path TO {schemas.search_path('plugins')}")
        async with core.transaction():
            await core.execute(f"SET LOCAL search_path TO {schemas.search_path('plugins')}")
            await core.execute(MIGRATION.read_text())
        if upgrade:
            assert await core.fetch("SELECT * FROM organization_plugin ORDER BY id") == snapshot
        else:
            keys = await seed(core)
        alpha, beta, installation, old, current = keys
        if worker:
            await check_workers(core, installer, admin, urls, schemas, alpha, beta)
            return
        if batch:
            await check_batches(core, installer, urls["installer"], schemas, alpha, beta)
            return
        assert await installer.fetchval("SELECT count(*) FROM plugin_removal_scopes") == 0
        writers = [await connect(urls["current"]) for _ in range(5)]
        await check_session(core, urls["core"], schemas, alpha, beta, installation, writers)
        await check_recipient_history(urls["core"], schemas, alpha, installation, old, current)
        insert = """INSERT INTO plugin_removal_scopes
                    (id,organization_id,organization_plugin_id,plugin_version_id,wheel_digest,layout_digest,created_at)
                    VALUES(gen_random_uuid(),$1,$2,$3,repeat('a',64),repeat('b',64),now())"""
        with pytest.raises(asyncpg.ForeignKeyViolationError):
            await core.execute(insert, beta, installation, current)
        with pytest.raises(asyncpg.InsufficientPrivilegeError):
            await installer.execute(insert, alpha, installation, old)
        for release in (old, current):
            await core.execute(insert, alpha, installation, release)
        with pytest.raises(asyncpg.UniqueViolationError):
            await core.execute(insert, alpha, installation, old)
        assert await installer.fetchval("SELECT count(*) FROM plugin_removal_scopes") == 2
        for conn in (core, installer):
            with pytest.raises(asyncpg.InsufficientPrivilegeError):
                await conn.execute("DELETE FROM plugin_removal_scopes")
        for role in ("old", "current"):
            plugin = await connect(urls[role])
            await plugin.execute(f"SET search_path TO {schemas.organization}")
            with pytest.raises(asyncpg.InsufficientPrivilegeError):
                await plugin.fetch(f"SELECT * FROM {schemas.plugins}.organization_plugin")
            query = "SELECT * FROM plugin_write_selection($1)"
            assert not await plugin.fetch(query, beta)
            rows = await plugin.fetch(query, alpha)
            if role == "old":
                assert not rows
            else:
                first = await core.fetchval("SELECT min(valid_from_at) FROM organization_plugin_versions WHERE id=$1", installation)
                assert [tuple(row) for row in rows] == [(installation, current, "enabled", first)]
                await core.execute("UPDATE organization_plugin SET state='removing' WHERE id=$1", installation)
                assert not await plugin.fetch(query, alpha)


        await check_layout(core, installer, urls["installer"], schemas, alpha, beta, installation, old, current)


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


async def check_layout(core, installer, dsn, schemas, alpha, beta, installation, old, current):
    schema = with_receipts(with_references(parse_plugin_schema("""schema: 1
tables:
  entries:
    description: Published records.
    columns:
      title: {type: text, nullable: false, description: Entry title.}
"""), {"version": 1, "targets": ["entry"]}))
    name = "removal_2_0_0"
    store = PluginRegistryStorage(connection_params=dsn, schemas=schemas)
    await store.open()
    try:
        async with store.transaction():
            await store.build_version(name, "plg_" + name, scram_verifier(secrets.token_hex(24)), schema, ())
        await core.execute(
            "UPDATE plugin_version SET schema_name=$1,database_user=$2 WHERE id=$3", name, "plg_" + name, current,
        )
        await core.execute("UPDATE plugin_version SET state='withdrawn' WHERE id=$1", old)
        await core.execute("UPDATE organization_plugin SET state='disabled' WHERE id=$1", installation)
        async with store.transaction():
            row = await store.removal_installation(alpha, installation)
            assert row.state.current_state == "disabled"
            assert await store.removal_installation(beta, installation) is None
            history = await store.installation_intervals(alpha, installation)
            assert [r.plugin_version_id for r in history] == [str(old), str(current)]
            scopes = await store.removal_scopes(alpha, installation)
            assert {s.plugin_version.id for s in scopes} == {str(old), str(current)}
            releases = await store.removal_releases(row.plugin_id)
            assert {v.id for v in releases} == {str(old), str(current)}
            release = next(v for v in releases if v.id == str(current))
            tables = await store.removal_layout(current)
            assert tables
            plan = await EventMachine().machine.run(
                INSTALLER, PlanRemovalBatchesAction(),
                PlanRemovalBatchesParams(release=current, namespace=name, login=release.database_user,
                                         declaration=schema, layout=tables), {},
            )
            assert plan.valid and plan.tables[-1] == "reference_admissions"
            assert {"entries", "entries_versions", "handled_events", "event_receipt_marks"} <= set(plan.tables)
            assert "reference_admission_states" not in plan.tables
            assert not await store.populated_tables(alpha, release, plan.tables)
        await installer.execute(
            f"INSERT INTO {name}.entries(id,organization_id,title,created_at) VALUES(gen_random_uuid(),$1,'Beta',now())", beta,
        )
        async with store.transaction():
            assert not await store.populated_tables(alpha, release, plan.tables)
            assert [t.id for t in await store.populated_tables(beta, release, plan.tables)] == ["entries"]
            assert tables == await store.removal_layout(current)
        await installer.execute(f"GRANT UPDATE (organization_id) ON {name}.reference_targets TO plg_{name}")
        async with store.removal_snapshot():
            changed = await store.removal_layout(current)
            plan = await EventMachine().machine.run(
                INSTALLER, PlanRemovalBatchesAction(),
                PlanRemovalBatchesParams(release=current, namespace=name, login=release.database_user,
                                         declaration=schema, layout=changed), {},
            )
            assert not plan.valid and not plan.tables
        await check_private_read(core, store, alpha, dsn, installation)

    finally:
        await store.close()


async def check_private_read(core, store, org, dsn, reader):
    """Use a real wheel, registry, plugin schema, kernel peer check and installer machine."""
    with TemporaryDirectory(dir="/tmp") as directory:
        address = Path(directory) / "inspection.sock"
        wheels = WheelStorage(Path(directory) / "wheels")
        runtime = PluginRuntimeStorage(Path(directory) / "runtime", dsn)
        password = secrets.token_hex(24)
        runtime.write_env("notes_0_4_0", "plg_notes_0_4_0", password, "test-only")
        passport = PASSPORT.replace("sdk: 1", "sdk: 2").replace("passport: 3", "passport: 7").replace("4.0,<5", "4.27,<5")
        passport += "\nreferences:\n  version: 1\n  targets: [note]\n"
        graph = {"schema_version": "2.1", "event_source": {"writer": "run.aoa.maxitor.notes", "capture": False},
                 "nodes": [], "edges": []}
        digest = wheels.put(wheel({
            "maxitor_notes/event-contract.json": json.dumps(project(graph, "0.4.0")),
            "maxitor_notes/maxitor-plugin.yaml": passport,
            "maxitor_notes-0.4.0.dist-info/METADATA": (
                "Metadata-Version: 2.1\nName: maxitor-notes\nVersion: 0.4.0\n"
                "Requires-Dist: maxitor-plugin-sdk>=2.4,<3\n"
            ),
        }))
        contents = wheels.contents(digest)
        definition = contents.plugin_schema(include_receipts=True)
        keys = core_keys(contents.file(contents.passport["database"]["foreign_keys"]), definition)
        installation, plugin, release = uuid4(), uuid4(), uuid4()
        async with store.transaction():
            await store.build_version("notes_0_4_0", "plg_notes_0_4_0", scram_verifier(password), definition, keys)
        async with core.transaction():
            actor = await core.fetchval('SELECT id FROM "user" WHERE organization_id=$1', org)
            await core.execute(
                """INSERT INTO plugin(id,passport_id,name,title,description,state,created_at)
                   VALUES($1,'run.aoa.maxitor.notes','notes','Notes','Fixture','listed',now())""", plugin,
            )
            await core.execute(
                """INSERT INTO plugin_version(id,plugin_id,version,purl,sha256,state,created_at,
                                              schema_name,database_user,deployed_at)
                   VALUES($1,$2,'0.4.0','pkg:generic/notes',$3,'active',now(),
                          'notes_0_4_0','plg_notes_0_4_0',now())""", release, plugin, digest,
            )
            await core.execute(
                """INSERT INTO organization_plugin(organization_id,id,plugin_id,plugin_version_id,
                                                   state,installed_by,created_at,updated_at)
                   VALUES($1,$2,$3,$4,'enabled',$5,now()-interval '1 minute',now())""",
                org, installation, plugin, release, actor,
            )
            await core.execute(
                """INSERT INTO organization_plugin_versions
                     (organization_id,id,valid_from_at,valid_to_at,operation,plugin_id,plugin_version_id,
                      state,installed_by,created_at,updated_at)
                   VALUES ($1,$2,now()-interval '1 minute',now(),'RequestInstallAction',$3,$4,
                           'installing',$5,now()-interval '1 minute',NULL),
                          ($1,$2,now(),NULL,'DeployAndInstallAction',$3,$4,
                           'enabled',$5,now()-interval '1 minute',now())""", org, installation, plugin, release, actor,
            )
        async with core.transaction():
            revoked, renewed = uuid4(), uuid4()
            await core.execute(
                """INSERT INTO plugin_event_periods(id,organization_id,provider_organization_plugin_id,
                       subscriber_organization_plugin_id,event_name,channel_code,level_code,full_input,
                       started_at,ended_at,revoked_at,created_at)
                   VALUES ($1,$2,$3,$4,'Published','business','info',false,now()-interval '1 minute',now(),now(),now()),
                          ($5,$2,$3,$4,'Published','business','info',false,now(),NULL,NULL,now())""",
                revoked, org, installation, reader, renewed,
            )
        async with store.removal_snapshot():
            losses = await store.removal_event_losses(org, installation)
            assert [loss.id for loss in losses] == [revoked]
            assert not await store.removal_event_losses(org, reader)
        with pytest.raises(HandleError) as refused:
            async with store.removal_snapshot():
                await store._execute("UPDATE organization_plugin SET reason=NULL WHERE false", ())
        assert isinstance(refused.value.__cause__, asyncpg.ReadOnlySQLTransactionError)
        async with store.transaction():
            await store._execute(
                """INSERT INTO notes_0_4_0.reference_admissions
                   (id,organization_id,organization_plugin_id,reference_admission_state,admission_epoch,created_at)
                   VALUES($1,$2,$3,'open',1,now())""", (uuid4(), org, installation),
            )
        connections = {REGISTRY: store, WHEELS_CONNECTION_KEY: wheels, RUNTIME_CONNECTION_KEY: runtime}
        async with removal_listener(address, EventMachine().machine, connections):
            request = InspectRemovalScopeParams(
                operation_id=uuid4(), organization=org, installation=installation, release=release,
                participants=(installation,),
            )
            client = RemovalInspectionController(address)
            result = await client.inspect(request)
            assert result is not None and result.verified and len(result.releases) == 1, result
            assert result.releases[0].wheel_digest == digest
            assert not hasattr(result, "bindings") and password not in result.model_dump_json()
            assert result.epochs == ((installation, 1),)
            assert result.inventories[0].participant.installation_id == installation
            async with store.removal_session(org, request.operation_id, (installation,)) as held:
                guarded = request.model_copy(update={"guard_pid": held.removal_pid, "expected_epochs": result.epochs})
                mismatch = await client.inspect(guarded.model_copy(update={"expected_epochs": ((installation, 2),)}))
                assert mismatch and not mismatch.inventories
                receipt = await client.inspect(guarded)
                assert receipt and receipt.inventories == result.inventories
                assert not held._require_connection().is_in_transaction()
                assert await client.inspect(guarded.model_copy(update={"operation_id": uuid4()})) is None
            note = uuid4()
            async with store.transaction():
                await store._execute(
                    """INSERT INTO notes_0_4_0.note(id,organization_id,writer_id,body,created_at)
                       VALUES($1,$2,$3,'private first draft',now())""", (note, org, actor),
                )
            before = await client.inspect(request)
            async with store.transaction():
                await store._execute(
                    """UPDATE notes_0_4_0.note SET body='private second draft', updated_at=now()
                       WHERE organization_id=$1 AND id=$2""", (org, note),
                )
            after = await client.inspect(request)
            assert before and before.verified and after and after.verified
            assert result.releases == before.releases == after.releases
            assert "private first draft" not in repr(before) and "private second draft" not in repr(after)
            assert not await core.fetchval(
                "SELECT EXISTS(SELECT 1 FROM plugin_removal_scopes WHERE organization_plugin_id=$1)", installation,
            )
            other = await client.inspect(request.model_copy(update={"organization": uuid4()}))
            assert other is not None and not other.verified and not other.releases


BATCH_SCHEMA = """schema: 1
tables:
  note:
    description: One current note.
    columns:
      body: {type: text, nullable: false, description: Note text.}
  note_tag:
    description: A child kept under a live composite foreign key.
    columns:
      note_id: {type: uuid, nullable: false, description: Parent note.}
    indexes: [[note_id]]
    keys:
      - {columns: [note_id], table: note, references: [id]}
"""
BATCH_NAMES = ("notes_0_4_0", "notes_0_4_1")


async def batch_releases(core, store, wheels, alpha, beta):
    """Deploy two reviewed wheels and keep Alpha's uninterrupted handover in the registry."""
    from maxitor.core.plugins.removal_target import RemovalTarget

    actor, requester = await core.fetchrow('SELECT id,account_id FROM "user" WHERE organization_id=$1', alpha)
    plugin, installation = uuid4(), uuid4()
    old, current = sorted((uuid4(), uuid4()))
    target = RemovalTarget(alpha, plugin, installation, current, "run.aoa.maxitor.notes")
    await core.execute(
        """INSERT INTO plugin(id,passport_id,name,title,description,state,created_at)
           VALUES($1,$2,'notes','Notes','Fixture','listed',now())""", plugin, target.passport_id,
    )
    for namespace, release, version in zip(BATCH_NAMES, (old, current), ("0.4.0", "0.4.1"), strict=True):
        passport = PASSPORT.replace("0.4.0", version)
        passport = passport.replace("sdk: 1", "sdk: 2").replace("passport: 3", "passport: 7").replace("4.0,<5", "4.27,<5")
        graph = {"schema_version": "2.1", "event_source": {"writer": target.passport_id, "capture": False},
                 "nodes": [], "edges": []}
        dist = f"maxitor_notes-{version}.dist-info/"
        digest = wheels.put(wheel({
            "maxitor_notes-0.4.0.dist-info/METADATA": None,
            "maxitor_notes/event-contract.json": json.dumps(project(graph, version)),
            dist + "METADATA": (
                f"Metadata-Version: 2.1\nName: maxitor-notes\nVersion: {version}\nRequires-Dist: maxitor-plugin-sdk>=2.4,<3\n"
            ),
            dist + "entry_points.txt": (
                "[maxitor.plugins]\nnotes = maxitor_notes\n[maxitor.installation_writes]\n"
                "notes = maxitor_plugin_sdk.check_installation_write_action:CheckInstallationWriteAction\n"
            ),
            "maxitor_notes/maxitor-plugin.yaml": passport,
            "maxitor_notes/schema.yaml": BATCH_SCHEMA,
            "maxitor_notes/foreign-keys.yaml": """foreign_keys:
  - from: {table: note, columns: [organization_id]}
    to: {schema: core, table: organization, columns: [id]}
""",
        }))
        contents = wheels.contents(digest)
        assert contents.guarded_writes
        password = secrets.token_hex(24)
        async with store.transaction():
            schema = contents.plugin_schema()
            keys = core_keys(contents.file(contents.passport["database"]["foreign_keys"]), schema)
            await store.build_version(namespace, "plg_" + namespace, scram_verifier(password), schema, keys)
        await core.execute(
            """INSERT INTO plugin_version(id,plugin_id,version,purl,sha256,state,created_at,schema_name,database_user,deployed_at)
               VALUES($1,$2,$3,'pkg:generic/notes',$4,'active',now(),$5,$6,now())""",
            release, plugin, version, digest, namespace, "plg_" + namespace,
        )
    async with core.transaction():
        for org, installed in ((alpha, installation), (beta, uuid4())):
            await core.execute(
                """INSERT INTO organization_plugin
                   (organization_id,id,plugin_id,plugin_version_id,state,installed_by,created_at,updated_at)
                   VALUES($1,$2,$3,$4,'enabled',$5,now(),now()+interval '2 us')""",
                org, installed, plugin, current, actor,
            )
            await core.execute(
                """INSERT INTO organization_plugin_versions
                   (organization_id,id,plugin_id,plugin_version_id,operation,state,installed_by,
                    valid_from_at,valid_to_at,created_at,updated_at)
                   VALUES($1,$2,$3,$4,'RequestInstallAction','installing',$6,now(),now()+interval '1 us',now(),NULL),
                         ($1,$2,$3,$4,'DeployAndInstallAction','enabled',$6,now()+interval '1 us',now()+interval '2 us',
                          now(),now()+interval '1 us'),
                         ($1,$2,$3,$5,'ControlledHandoverAction','enabled',$6,now()+interval '2 us',NULL,now(),now()+interval '2 us')""",
                org, installed, plugin, old, current, actor,
            )
    return target, requester, password


async def accept_batches(core, store, machine, connections, target, requester):
    """Freeze the actual reviewed layouts and the exact installation transition as one fixture transaction."""
    from maxitor.core.plugins.actions.inspect_removal_scope_action import InspectRemovalScopeAction

    org, installed = target.organization, target.installation
    async with store.removal_snapshot():
        periods = await store.access_periods(org)
        enabled = next(row for row in periods if row.id == str(installed))
        assert enabled.valid_from_at == (await store.active_period(org, installed)).since
        review = await machine.run(INSTALLER, InspectRemovalScopeAction(), InspectRemovalScopeParams(
            organization=org, installation=installed, release=target.release, operation_id=uuid4(),
        ), connections)
    assert review.verified and review.guarded_writes and len(review.releases) == 2
    assert [(t.namespace, t.id) for t in review.tables] == [
        (namespace, table) for namespace in BATCH_NAMES for table in ("note_tag_versions", "note_tag", "note_versions", "note")
    ]
    async with core.transaction():
        for release in review.releases:
            await core.execute(
                """INSERT INTO plugin_removal_scopes
                   (id,organization_id,organization_plugin_id,plugin_version_id,wheel_digest,layout_digest,created_at)
                   VALUES(gen_random_uuid(),$1,$2,$3,$4,$5,now())""",
                org, installed, release.release, release.wheel_digest, release.layout_digest,
            )
        await core.execute(
            """UPDATE organization_plugin_versions SET valid_to_at=now()
               WHERE organization_id=$1 AND id=$2 AND valid_to_at IS NULL""", org, installed,
        )
        await core.execute(
            """UPDATE organization_plugin SET state='removing', updated_at=now() WHERE organization_id=$1 AND id=$2""",
            org, installed,
        )
        await core.execute(
            """INSERT INTO organization_plugin_versions
               (organization_id,id,plugin_id,plugin_version_id,operation,state,installed_by,valid_from_at,created_at,updated_at,author_id)
               SELECT organization_id,id,plugin_id,plugin_version_id,'RemovePluginAction',state,installed_by,now(),created_at,now(),$3
               FROM organization_plugin WHERE organization_id=$1 AND id=$2""", org, installed, requester,
        )
    return review.tables


async def batch_rows(installer, alpha, beta, *, revisions=2501, sizes=(80000, 2501)):
    """Beta reuses the same id, adjacent revision times and complete child key."""
    for namespace, size in zip(BATCH_NAMES, sizes, strict=True):
        for org, count in ((beta, size), (alpha, 1)):
            await installer.execute(
                f"""INSERT INTO {namespace}.note(organization_id,id,body,created_at)
                    SELECT $1,md5(i::text)::uuid,'fixture',now() FROM generate_series(1,$2::integer) i""", org, count,
            )
            await installer.execute(
                f"""INSERT INTO {namespace}.note_tag(organization_id,id,note_id,created_at)
                    SELECT organization_id,id,id,created_at FROM {namespace}.note WHERE organization_id=$1""", org,
            )
            await installer.execute(
                f"""INSERT INTO {namespace}.note_versions(organization_id,id,valid_from_at,valid_to_at,operation,body,created_at)
                    SELECT $1,md5((CASE WHEN i<=$3 THEN 1 ELSE i END)::text)::uuid,t,t+interval '1 second','edit','v',t
                    FROM (SELECT i,timestamptz '2023-01-01 UTC'+i*interval '1 second' t FROM generate_series(1,$2::integer) i) s""",
                org, max(revisions, count), revisions,
            )
        for name in ("note", "note_tag", "note_versions"):
            await installer.execute(f"VACUUM ANALYZE {namespace}.{name}")
    await installer.execute(
        """CREATE TEMP TABLE saved_copy AS SELECT * FROM notes_0_4_0.note_versions WHERE organization_id=$1""", alpha,
    )


async def kept_rows(installer, beta):
    """Compare every field of Beta's rows and the isolated backup without logging values."""
    kept = []
    for relation in [f"{ns}.{name}" for ns in BATCH_NAMES for name in ("note", "note_tag", "note_versions")] + ["saved_copy"]:
        where = " WHERE organization_id=$1" if relation != "saved_copy" else ""
        row = await installer.fetchrow(
            f"SELECT count(*),sum(hashtextextended(to_jsonb(t)::text,0)) FROM {relation} t{where}", *((beta,) if where else ()),
        )
        kept.append(tuple(row))
    assert [row[0] for row in kept] == [80000] * 3 + [2501] * 4
    return kept


async def batch_plans(store, alpha, beta, tables):
    """Run the actual delete and progress SQL with EXPLAIN ANALYZE. Roll back even a successful trial."""
    _, child, history, parent = tables[:4]
    assert history.primary_key == ("organization_id", "id", "valid_from_at")
    db = store._require_connection()

    def nodes(plan):
        yield plan
        for nested in plan.get("Plans", ()):
            yield from nodes(nested)

    async def indexed(label, query, args, indexes=1):
        result = json.loads(await db.fetchval("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + query, *args))[0]
        plan = list(nodes(result["Plan"]))
        assert not any(n["Node Type"] == "Seq Scan" for n in plan), label
        paths = [n for n in plan if "Index Name" in n]
        assert len(paths) >= indexes and all("organization_id" in n.get("Index Cond", "") for n in paths), label
        print(label, [(n["Node Type"], n["Index Name"], n["Actual Rows"]) for n in paths],
              "shared blocks", sum(result["Plan"]["Shared " + key + " Blocks"] for key in ("Hit", "Read")))
        return result

    # Probe the same key and period in both tenants before inspecting any planner choices.
    with pytest.raises(RuntimeError, match="rollback collision"):
        async with store.transaction():
            affected = await db.fetchrow(store.removal_batch_sql(history), alpha, 1)
            assert await store.count_removal_rows(beta, (history,)) == 80000, "a reused key crossed organizations"
            assert await store.count_removal_rows(alpha, (history,)) == 2500, "valid_from_at must select one revision"
            assert affected["selected"] == affected["deleted"] == 1
            raise RuntimeError("rollback collision")

    with pytest.raises(RuntimeError, match="rollback plans"):
        async with store.transaction():
            probes = []
            with db.query_logger(probes.append):
                assert await store.has_removal_rows(alpha, history)
                assert await store.count_removal_rows(alpha, (history,)) == 2501
                await asyncio.sleep(0)
            assert len(probes) == 2
            for label, probe in zip(("presence", "progress"), probes, strict=True):
                await indexed(label, probe.query, probe.args)
            trial = await indexed("history selection and deletion", store.removal_batch_sql(history), (alpha, 1000), 2)
            limit = next(n for n in nodes(trial["Plan"]) if n["Node Type"] == "Limit")
            assert limit["Actual Rows"] == 1000
            assert await store.count_removal_rows(alpha, (history,)) == 1501
            assert await store.delete_removal_rows(alpha, child, 1000) == 1
            # PostgreSQL reports trigger calls but omits their nested plans. Explain the FK's child lookup separately.
            await indexed("foreign key", """SELECT 1 FROM ONLY notes_0_4_0.note_tag t
                           WHERE organization_id=$1 AND note_id=md5('1')::uuid FOR KEY SHARE OF t""", (alpha,))
            trial = await indexed("parent delete", store.removal_batch_sql(parent), (alpha, 1000), 2)
            assert any(t.get("Constraint Name") == "note_tag_k1" and t["Calls"] == 1 for t in trial["Triggers"])
            raise RuntimeError("rollback plans")


async def check_batches(core, installer, dsn, schemas, alpha, beta):
    """Own the commits, pause between them and read progress on separate read-only snapshots."""
    from maxitor.core.plugins.actions.read_removal_progress_action import (
        ReadRemovalProgressAction,
        ReadRemovalProgressParams,
    )
    from maxitor.core.plugins.actions.remove_plugin_batch_action import RemovePluginBatchAction, RemovePluginBatchParams
    from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import PluginRegistryStorageWrapper

    store = PluginRegistryStorage(connection_params=dsn, schemas=schemas)
    machine = EventMachine().machine
    async with AsyncExitStack() as stack:
        directory = stack.enter_context(TemporaryDirectory())
        wheels = WheelStorage(Path(directory) / "wheels")
        await store.open()
        stack.push_async_callback(store.close)
        connections = {REGISTRY: PluginRegistryStorageWrapper(store), WHEELS_CONNECTION_KEY: wheels}
        target, requester, password = await batch_releases(core, store, wheels, alpha, beta)
        writer = await asyncpg.connect(dsn, user="plg_notes_0_4_1", password=password)
        stack.push_async_callback(writer.close)
        assert await writer.fetchval("SELECT current_user") == "plg_notes_0_4_1"
        await batch_rows(installer, alpha, beta)
        kept = await kept_rows(installer, beta)
        tables = await accept_batches(core, store, machine, connections, target, requester)

        async def progress(expected):
            async with store.removal_snapshot():
                result = await machine.run(INSTALLER, ReadRemovalProgressAction(), ReadRemovalProgressParams(
                    organization=alpha, installation=target.installation,
                ), connections)
                assert result.available and result.remaining_records == expected, expected

        async def batch(limit):
            result = await machine.run(INSTALLER, RemovePluginBatchAction(), RemovePluginBatchParams(
                target=target, limit=limit,
            ), connections)
            assert store._require_connection().is_in_transaction()
            return result.deleted

        await batch_plans(store, alpha, beta, tables)
        remaining = 2 * (2501 + 1 + 1)
        await progress(remaining)
        with pytest.raises(RuntimeError, match="owner rollback"):
            async with store.transaction():
                assert await batch(1000) == 1
                assert not await store.has_removal_rows(alpha, tables[1])
                assert await installer.fetchval("SELECT count(*) FROM notes_0_4_0.note_tag WHERE organization_id=$1", alpha) == 1
                raise RuntimeError("owner rollback")
        await progress(remaining)
        for namespace, limit, sizes in ((BATCH_NAMES[0], 1000, (1000, 1000, 501)), (BATCH_NAMES[1], 600, (600, 600, 600, 600, 101))):
            history = 2501
            for table, count in (("note_tag", 1), *(("note_versions", n) for n in sizes), ("note", 1)):
                async with store.transaction():
                    assert await batch(limit) == count
                remaining -= count
                await progress(remaining)
                if table == "note_versions":
                    history -= count
                    first = await installer.fetchval(
                        f"""SELECT extract(epoch FROM min(valid_from_at)-timestamptz '2023-01-01 UTC')::int
                            FROM {namespace}.note_versions WHERE organization_id=$1""", alpha,
                    )
                    assert first == (2502 - history if history else None)
                else:
                    assert not await installer.fetchval(
                        f"SELECT EXISTS(SELECT 1 FROM {namespace}.{table} WHERE organization_id=$1)", alpha,
                    )
                assert not store._require_connection().is_in_transaction()
                # Interleave independent transactions while the batch owner holds no change lock.
                async with asyncio.timeout(3), writer.transaction():
                    for org in (alpha, beta):
                        assert await writer.fetchval("SELECT pg_try_advisory_xact_lock(hashtext($1))", f"organization:{org}")
                    assert not await writer.fetch("SELECT * FROM plugin_write_selection($1)", alpha)
                    assert await writer.fetchval("SELECT release_id FROM plugin_write_selection($1)", beta) == target.release
                    assert await writer.execute(
                        "UPDATE note SET body=body WHERE organization_id=$1 AND id=md5('1')::uuid", beta,
                    ) == "UPDATE 1"
            print(namespace, "history", sizes, "remaining", remaining)
        assert remaining == 0
        async with store.transaction():
            assert await batch(1000) == 0
        assert await kept_rows(installer, beta) == kept
        assert await core.fetchval("SELECT state FROM organization_plugin WHERE id=$1", target.installation) == "removing"
        print("Owner rollback, Beta, backup and concurrent commits passed")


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


async def check_workers(core, installer, admin, urls, schemas, alpha, beta):
    """Use production discovery and run actions with a fresh installer connection for every competing call."""
    from maxitor.core.plugins.actions.run_plugin_removal_action import RunPluginRemovalAction, RunPluginRemovalParams
    from maxitor.core.plugins.actions.take_up_removals_action import TakeUpRemovalsAction, TakeUpRemovalsParams
    from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import PluginRegistryStorageWrapper
    from maxitor.plugin_installer.installer_context import installer_context
    from maxitor.plugin_installer.loop import run_action
    from maxitor.plugin_installer.settings import InstallerSettings

    from aoa.action_machine.graph.node_graph_coordinator_factory import create_node_graph_coordinator
    from aoa.action_machine.logging.log_coordinator import LogCoordinator
    from aoa.action_machine.resources import PerCallConnection
    from aoa.action_machine.runtime.action_product_machine import ActionProductMachine
    from tests.fakes import KeptLogger

    # Capture typed events without printing installation identifiers to the stand log.
    log = KeptLogger()
    machine = ActionProductMachine(graph_coordinator=create_node_graph_coordinator(), log_coordinator=LogCoordinator(loggers=[log]))
    settings = InstallerSettings(dsn=urls["installer"], schemas=schemas, removal_batch_size=2, removal_pause_ms=15)
    context = installer_context(settings)
    async with AsyncExitStack() as stack:
        store = PluginRegistryStorage(connection_params=settings.dsn, schemas=schemas)
        viewer = PluginRegistryStorage(connection_params=urls["core"], schemas=schemas)
        for connection in (store, viewer):
            await connection.open()
            stack.push_async_callback(connection.close)
        directory = stack.enter_context(TemporaryDirectory())
        wheels = WheelStorage(Path(directory) / "wheels")
        target, peer, tables, requester = await prepare_workers(
            core, installer, store, machine, {REGISTRY: PluginRegistryStorageWrapper(store), WHEELS_CONNECTION_KEY: wheels},
            alpha, beta,
        )
        connections = {
            REGISTRY: PerCallConnection(
                factory=lambda: PluginRegistryStorage(connection_params=settings.dsn, schemas=schemas),
                finalize=lambda registry: registry.close(),
            ),
            WHEELS_CONNECTION_KEY: wheels,
        }

        async def run(item):
            result = await run_action(
                machine, connections, RunPluginRemovalAction(), RunPluginRemovalParams(target=item), context=context,
            )
            return result.outcome

        async def scan(*expected):
            result = await run_action(
                machine, connections, TakeUpRemovalsAction(), TakeUpRemovalsParams(), context=context,
            )
            found = [item for item in result.targets if item.plugin == target.plugin]
            assert len(found) == len(expected) and set(found) == set(expected)

        async def progress(item, amount, *operations):
            async with store.removal_snapshot():
                assert await store.count_removal_rows(item.organization, tables) == amount
            history = await worker_history(core, item)
            assert [row["operation"] for row in history] == ["RemovePluginAction", *operations]

        await lost_worker_claim(store, settings.dsn, schemas, target, peer, tables[1])
        await scan(target, peer)
        await scan(target, peer)
        await progress(target, 14)
        await progress(peer, 14)
        async with interrupted_worker(admin, installer, target, run, "pickup"):
            async with asyncio.timeout(3):
                assert await run(target) == "busy"
                await scan(target, peer)
            async with asyncio.timeout(12):
                assert await run(peer) == "removed"
            await progress(target, 14)
            await progress(peer, 0, "RemovalPickup", "CompletePluginRemovalAction")
            completed = await completed_worker(core, viewer, peer, requester, 0)
            assert log.events() == ["PluginRemovedEvent"]
            assert log.lines[0][1].installation_id == str(peer.installation)
            assert log.lines[0][1].occurred_at == completed[-1]["valid_from_at"].isoformat()
        await scan(target)
        await progress(target, 14)
        print("First pickup rolled back, Beta completed during Alpha contention")

        # A child and the first two revisions committed. The fourth revision pins the next batch.
        async with interrupted_worker(admin, installer, target, run, "batch"):
            await progress(target, 11, "RemovalPickup")
            async with asyncio.timeout(3):
                assert await run(target) == "busy"
                await scan(target)
        await progress(target, 11, "RemovalPickup")
        assert log.events() == ["PluginRemovedEvent"]
        print("Lost installer retained 11 of 14 records after two committed batches")

        async with interrupted_worker(admin, installer, target, run, "completion"):
            await progress(target, 0, "RemovalPickup", "RemovalTakeover")
            async with asyncio.timeout(3):
                assert await run(target) == "busy"
                await scan(target)
        await progress(target, 0, "RemovalPickup", "RemovalTakeover")
        await scan(target)
        assert log.events() == ["PluginRemovedEvent", "PluginRemovalResumedEvent"]
        # Even with no rows left, a changed prior deployment must not authorize completion.
        await installer.execute("CREATE INDEX fixture_layout_change ON notes_0_4_0.note(body)")
        try:
            with pytest.raises((ValueError, HandleError)):
                await run(target)
            await progress(target, 0, "RemovalPickup", "RemovalTakeover")
        finally:
            await installer.execute("DROP INDEX notes_0_4_0.fixture_layout_change")
        # Re-read physical presence even after a previous worker observed zero.
        await installer.execute(
            """INSERT INTO notes_0_4_0.note(organization_id,id,body,created_at)
               VALUES($1,gen_random_uuid(),'late fixture',now())""", alpha,
        )
        assert await run(target) == "removed"
        await progress(target, 0, "RemovalPickup", "RemovalTakeover", "RemovalTakeover", "CompletePluginRemovalAction")
        terminal = await completed_worker(core, viewer, target, requester, 2)
        await scan()
        assert await run(target) == "stale"
        # A delayed candidate cannot select the fresh row or erase its same-key object.
        await core.execute(
            """INSERT INTO organization_plugin(organization_id,id,plugin_id,plugin_version_id,state,installed_by,created_at)
               SELECT organization_id,gen_random_uuid(),plugin_id,plugin_version_id,'enabled',installed_by,now()
               FROM organization_plugin WHERE organization_id=$1 AND id=$2""", alpha, target.installation,
        )
        await installer.execute(
            """INSERT INTO notes_0_4_1.note(organization_id,id,body,created_at)
               VALUES($1,md5('1')::uuid,'replacement',now())""", alpha,
        )
        assert await run(target) == "stale"
        await scan()
        assert await worker_history(core, target) == terminal
        assert await installer.fetchval(
            "SELECT count(*) FROM notes_0_4_1.note WHERE organization_id=$1 AND body='replacement'", alpha,
        ) == 1
        assert log.events() == [
            "PluginRemovedEvent", "PluginRemovalResumedEvent", "PluginRemovalResumedEvent", "PluginRemovedEvent",
        ]
        for (_, event), row in zip(log.lines[1:], terminal[2:], strict=True):
            assert event.organization_id == str(alpha) and event.installation_id == str(target.installation)
            assert event.occurred_at == row["valid_from_at"].isoformat()
        print("Interrupted finalization recovered, one completion and no stale replay")


async def main():
    parser = ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--batch", action="store_true", help="Run only the isolated physical batch and query plan case")
    selection.add_argument("--worker", action="store_true", help="Run only the installer competition and recovery case")
    args = parser.parse_args()
    local_only()
    previous = sorted(p for p in MIGRATION.parent.glob("*.sql") if p.name < "0016_")
    assert hashlib.sha256(b"".join(p.read_bytes() for p in previous)).hexdigest() == BASELINE
    assert MIGRATION.is_file(), MIGRATION.name
    with TemporaryDirectory() as directory:
        state = claim(Path(directory))
        if args.batch or args.worker:
            mode = "batch" if args.batch else "worker"
            with isolated(state, mode) as (_, url):
                await exercise(url, False, batch=args.batch, worker=args.worker)
            print(f"{mode} removal registry passed")
            return
        for mode in ("fresh", "upgrade"):
            with isolated(state, mode) as (_, url):
                await exercise(url, mode == "upgrade")
            print(f"{mode} removal registry passed")


if __name__ == "__main__":
    asyncio.run(main())
