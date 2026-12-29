"""Validate physical ownership and inspect a real installation through the private socket."""

import json
import secrets
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import asyncpg
import pytest
from maxitor.core.plugins.actions.inspect_removal_scope_action import InspectRemovalScopeParams
from maxitor.core.plugins.actions.plan_removal_batches_action import PlanRemovalBatchesAction, PlanRemovalBatchesParams
from maxitor.core.plugins.core_keys import core_keys
from maxitor.core.plugins.removal_inspection_controller import RemovalInspectionController
from maxitor.core.plugins.scram import scram_verifier
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from maxitor.core.plugins.storage.plugin_runtime_storage import RUNTIME_CONNECTION_KEY, PluginRuntimeStorage
from maxitor.core.plugins.storage.wheel_storage import WHEELS_CONNECTION_KEY, WheelStorage
from maxitor.plugin_installer.loop import INSTALLER
from maxitor.plugin_installer.removal_inspection import removal_listener
from maxitor_plugin_sdk.events.machine import EventMachine
from maxitor_plugin_sdk.events.projection import project
from maxitor_plugin_sdk.plugin_schema import parse_plugin_schema, with_receipts, with_references

from aoa.action_machine.exceptions.handle_error import HandleError
from tests.plugin_wheels import PASSPORT, wheel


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
