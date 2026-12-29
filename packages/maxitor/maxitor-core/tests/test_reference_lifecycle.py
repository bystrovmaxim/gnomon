"""Exercise selection, held migration and independent restoration through the real actions."""

import asyncio
from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from maxitor.core.plugins.actions.check_reference_change_action import (
    CheckReferenceChangeAction,
    CheckReferenceChangeParams,
)
from maxitor.core.plugins.actions.controlled_handover_action import ControlledHandoverAction, HandoverParams
from maxitor.core.plugins.actions.prepare_reference_restore_action import (
    PrepareReferenceRestoreAction,
    PrepareReferenceRestoreParams,
)
from maxitor.core.plugins.handover_controller import HandoverController
from maxitor.core.plugins.installer_role import InstallerRole
from maxitor.core.plugins.reference_restore import ReferenceRestore
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from maxitor.core.plugins.storage.plugin_runtime_storage import PluginRuntimeStorage
from maxitor.plugin_installer.handover import ReferenceBackend, reference_transfer
from maxitor.plugin_installer.process import connections_of, recover_references
from maxitor.plugin_installer.settings import InstallerSettings
from maxitor_notes.actions.inventory_published_notes_action import InventoryPublishedNotesAction
from maxitor_notes.storage.notes_storage import NOTES_CONNECTION_KEY, NotesStorage
from maxitor_plugin_sdk.events.machine import EventMachine
from maxitor_plugin_sdk.events.sender import Sender
from maxitor_plugin_sdk.events.writer_handover import WriterHandover
from maxitor_plugin_sdk.plugin_schema import reference_statements
from maxitor_plugin_sdk.references import (
    ReferenceBody,
    ReferenceDeclarations,
    ReferenceObject,
    ReferenceSlot,
    ReferenceUse,
)
from maxitor_plugin_sdk.references.actions.backfill_references_action import (
    BackfillReferencesAction,
    BackfillReferencesParams,
)
from maxitor_plugin_sdk.references.actions.hold_reference_admission_action import (
    HoldReferenceAdmissionAction,
    HoldReferenceAdmissionParams,
)
from maxitor_plugin_sdk.references.actions.inspect_reference_inventory_action import (
    InspectReferenceInventoryAction,
    InspectReferenceInventoryParams,
)
from maxitor_plugin_sdk.references.actions.recover_reference_admission_action import (
    RecoverReferenceAdmissionAction,
    RecoverReferenceAdmissionParams,
)
from maxitor_plugin_sdk.references.reference_domain_inventory import (
    ReferenceDomainInventoryParams,
    ReferenceDomainInventoryResult,
)
from maxitor_plugin_sdk.references.reference_inventory import ReferenceInventory
from maxitor_plugin_sdk.references.reference_maintenance_role import ReferenceMaintenanceRole
from maxitor_plugin_sdk.references.reference_participant import ReferenceParticipant
from maxitor_plugin_sdk.references.reference_slot_import import ReferenceSlotImport
from maxitor_plugin_sdk.references.storage.reference_maintenance_storage import MAINTENANCE, ReferenceMaintenanceStorage

from aoa.action_machine.context import Context, UserInfo
from aoa.action_machine.resources.postgres import PostgresPool
from tests.events_host.fixtures import BIRCH, ORG, observer, offered, service, subscribe
from tests.events_host.fixtures import database as database
from tests.events_host.fixtures import packaged as packaged
from tests.events_host.handover import prepare
from tests.test_optional_connections import edge, item

CURRENT = datetime.now(UTC)
INSTALLER = Context(user=UserInfo(user_id="installer", roles=(InstallerRole,)))
PRIVATE = Context(user=UserInfo(user_id="private", roles=(ReferenceMaintenanceRole,)))
OWNER = item(
    "catalog", organization=ORG, version_id=str(uuid4()), installation=str(uuid4()), period=CURRENT,
    digest="a" * 64, references=ReferenceDeclarations(version=1, targets=("entry",)),
)
CONSUMER = item(
    "board", edge("catalog"), organization=ORG, version_id=str(uuid4()), installation=str(uuid4()),
    period=CURRENT, digest="b" * 64,
    references=ReferenceDeclarations(version=1, uses=(ReferenceUse(
        owner="test.catalog", target="entry", source="card", relation="attachment",
    ),)),
)


async def change(operation, candidate, *selections, **kw):
    return await EventMachine().machine.run(
        INSTALLER, CheckReferenceChangeAction(),
        CheckReferenceChangeParams(
            organization=UUID(ORG), operation=operation, candidate=candidate, selections=selections, **kw,
        ), {},
    )


async def test_disabling_preserves_protection_and_reopening_requires_current_authority():
    disabled = replace(OWNER, state="disabled")
    assert (await change("disable", disabled, OWNER, CONSUMER)).allowed
    assert (await change("enable", OWNER, disabled, CONSUMER)).allowed
    assert not (await change("enable", replace(OWNER, approved=False), disabled, CONSUMER)).allowed
    required = replace(CONSUMER, needs=(edge("catalog", False),))
    assert not (await change("disable", disabled, OWNER, required)).allowed
    assert (await change("disable", replace(CONSUMER, state="disabled"), OWNER, CONSUMER)).allowed


async def test_lost_contract_or_incompatible_peer_blocks_switch_even_if_peer_is_disabled():
    for participant, peer in ((OWNER, CONSUMER), (CONSUMER, OWNER)):
        replacement = replace(participant, version_id=str(uuid4()), version="1.1.0")
        assert (await change("switch", replacement, participant, peer)).allowed
        assert not (await change(
            "switch", replace(replacement, references=ReferenceDeclarations()), participant, replace(peer, state="disabled"),
        )).allowed
    incompatible = replace(OWNER, version_id=str(uuid4()), version="2.0.0")
    assert not (await change("switch", incompatible, OWNER, replace(CONSUMER, state="disabled"))).allowed


@pytest.mark.parametrize("candidate", [OWNER, CONSUMER, None])
async def test_destructive_preflight_requires_exact_held_proof_from_both_sides(candidate):
    operation = uuid4()
    purpose = "remove" if candidate else "remove_organization"
    proofs = tuple(ReferenceInventory(
        participant=ReferenceParticipant(
            organization_id=UUID(ORG), installation_id=UUID(s.installation), release_id=UUID(s.version_id),
            digest=s.digest, period=s.period, roles=("owner",) if s is OWNER else ("consumer",),
        ), epoch=2, operation_id=operation,
    ) for s in (OWNER, CONSUMER))

    async def allowed(*inventories):
        result = await change(
            purpose, candidate, OWNER, CONSUMER, operation_id=operation, inventories=inventories,
            epochs=tuple((p.participant.installation_id, p.epoch) for p in proofs),
        )
        return result.allowed

    owner, consumer = proofs
    assert await allowed(*proofs)
    assert not await allowed(owner)
    assert not await allowed(replace(owner, operation_id=uuid4()), consumer)
    assert not await allowed(replace(owner, epoch=3), consumer)
    assert not await allowed(owner, replace(consumer, pending=(uuid4(),)))
    assert not await allowed(replace(owner, participant=replace(owner.participant, organization_id=UUID(BIRCH))), consumer)
    assert not await allowed(replace(owner, participant=replace(owner.participant, release_id=uuid4())), consumer)
    assert not await allowed(replace(owner, live=(uuid4(),)), consumer)
    assert not await allowed(owner, replace(consumer, releases=(uuid4(),)))


async def test_held_inventory_drains_old_writers_imports_once_and_rejects_one_sided_restore(database):
    machine = EventMachine().machine
    db = await observer(database)
    operation = uuid4()
    stores = []
    scopes = []
    logins = []
    password = database["postgres"].split("@")[0].rsplit(":", 1)[1]
    try:
        for row, role in ((OWNER, "owner"), (CONSUMER, "consumer")):
            schema, user = f"adopt_{role}", f"plg_adopt_{role}"
            await db.execute(f"""CREATE ROLE {user} LOGIN PASSWORD '{password}';
              CREATE SCHEMA {schema} AUTHORIZATION maxitor_installer;
              ALTER ROLE {user} SET search_path = {schema};
              SET ROLE maxitor_installer; SET search_path = {schema};""")
            for statement in reference_statements((role,)):
                await db.execute(statement)
            await db.execute("""INSERT INTO reference_admissions
                    (id,organization_id,organization_plugin_id,reference_admission_state,admission_epoch,created_at)
                    VALUES ($1,$2,$3,'open',1,now())""", uuid4(), ORG, row.installation)
            await db.execute(f"""CREATE TABLE note (organization_id uuid, id uuid);
                GRANT USAGE ON SCHEMA {schema} TO {user};
                GRANT SELECT, INSERT ON ALL TABLES IN SCHEMA {schema} TO {user};
                REVOKE INSERT ON reference_admissions FROM {user}; RESET ROLE; SET search_path TO app,ext_events;""")
            party = ReferenceParticipant(UUID(ORG), UUID(row.installation), UUID(row.version_id), row.digest, CURRENT, (role,))
            login = database["postgres"].replace("://postgres:", f"://{user}:")
            logins.append(login)
            admin = ReferenceMaintenanceStorage(
                party, schema=schema, user="postgres", connection_params=database["postgres"] + "?search_path=" + schema,
            )
            try:
                await admin.open()
                # Keep an old writer in flight until the hold has reached the same admission lock.
                async with db.transaction():
                    await db.execute(
                        "SELECT pg_advisory_xact_lock_shared(hashtextextended($1::text,0))",
                        f"admission:{ORG}:{row.installation}",
                    )
                    hold = asyncio.create_task(machine.run(PRIVATE, HoldReferenceAdmissionAction(), HoldReferenceAdmissionParams(
                        participant=party, operation_id=operation, epoch=1,
                    ), {MAINTENANCE: admin}))
                    await asyncio.sleep(0.05)
                    assert not hold.done()
                assert (await hold).epoch == 2
                with pytest.raises(ValueError, match="stale"):
                    await machine.run(PRIVATE, HoldReferenceAdmissionAction(), HoldReferenceAdmissionParams(
                        participant=party, operation_id=uuid4(), epoch=1,
                    ), {MAINTENANCE: admin})
            finally:
                await admin.close()
            store = ReferenceMaintenanceStorage(party, schema=schema, user=user, connection_params=login)
            await store.open()
            stores.append(store)
            scopes.append(ReferenceDomainInventoryParams(participant=party, operation_id=operation, epoch=2))

        async def inspect(position, epoch=2):
            return (await machine.run(PRIVATE, InspectReferenceInventoryAction(), InspectReferenceInventoryParams(
                participant=scopes[position].participant, operation_id=operation, epoch=epoch,
            ), {MAINTENANCE: stores[position]})).inventory

        async def backfill(position, domain, **kwargs):
            return await machine.run(PRIVATE, BackfillReferencesAction(), BackfillReferencesParams(
                domain=domain, **kwargs,
            ), {MAINTENANCE: stores[position]})

        note = uuid4()
        await db.execute("INSERT INTO adopt_owner.note VALUES ($1,$2),($3,$4)", ORG, note, BIRCH, uuid4())
        notes = NotesStorage(connection_params=logins[0])
        await notes.open()
        try:
            domain = await machine.run(PRIVATE, InventoryPublishedNotesAction(), scopes[0], {NOTES_CONNECTION_KEY: notes})
        finally:
            await notes.close()
        assert domain.targets == (("note", str(note)),)
        await backfill(0, domain)
        before = await inspect(0)
        await backfill(0, domain)
        assert await inspect(0) == before
        with pytest.raises(ValueError, match="stale"):
            await inspect(0, epoch=1)
        body = ReferenceBody(
            operation_id=uuid4(), generation=uuid4(), target=before.targets[0],
            source=ReferenceObject(type="card", key="42", lifetime=uuid4()), relation="attachment",
            slot=ReferenceSlot(id=uuid4(), key="main", version=2),
        )
        link = ReferenceSlotImport(UUID(CONSUMER.installation), UUID(OWNER.installation), OWNER.passport_id, "demo", body)
        consumer = ReferenceDomainInventoryResult(scope=scopes[1], slots=(link,))
        with pytest.raises(ValueError, match="missing owner protection"):
            await backfill(1, consumer, owners=(before,))
        for _ in range(2):
            await backfill(0, domain, consumers=(consumer,))
            protected = await inspect(0)
            await backfill(1, consumer, owners=(protected,))
        saved = await inspect(1)
        assert saved.attachments == protected.protections == (link.evidence(),)

        async def reopened(selected, peer, expected):
            return (await machine.run(PRIVATE, RecoverReferenceAdmissionAction(), RecoverReferenceAdmissionParams(
                selected=selected.participant, operation_id=operation, epoch=3, previous=expected,
                current=replace(selected, epoch=3), required=((peer.participant, 2),), peers=(peer,),
            ), {})).verified

        assert await reopened(saved, protected, saved)
        assert await reopened(protected, saved, protected)
        assert not await reopened(saved, before, saved)
        assert not await reopened(before, saved, protected)
        assert not await reopened(protected, saved, None)
        assert not await reopened(saved, replace(protected, epoch=1), saved)
    finally:
        for store in stores:
            await store.close()
        await db.close()


async def verify_rollback(db, switch, first, second, lifetime):
    """Prove that rollback moves the edited row but retains the selected object's lifetime."""
    await db.execute("UPDATE reader_2_0_0.effects SET total=9 WHERE organization_id=$1", ORG)
    back = uuid4()
    assert (await switch(back, second, first)).switched
    assert await db.fetchval("SELECT total FROM reader_1_0_0.effects WHERE organization_id=$1", ORG) == 9
    assert await db.fetchval(f"SELECT total FROM reference_backup_{back.hex}.effects WHERE organization_id=$1", ORG) == 2
    assert await db.fetchval("SELECT id FROM reader_1_0_0.reference_targets WHERE organization_id=$1", ORG) == lifetime
    assert await db.fetchval("SELECT reference_admission_state FROM reader_1_0_0.reference_admissions") == "open"
    assert await db.fetchval("SELECT reference_admission_state FROM reader_2_0_0.reference_admissions") == "held"
    assert not await db.fetchval(f"SELECT 1 FROM reference_backup_{back.hex}.effects WHERE organization_id=$1", BIRCH)


async def verify_recovery(db, installer, tmp_path, machine, store, installation, first):
    """Fence the inactive selection and reopen only an intact checkpoint of its active peer."""
    await db.execute("""UPDATE reader_2_0_0.reference_admissions SET reference_admission_state='open',
         maintenance_operation_id=NULL""")
    async with PostgresPool(installer, min_size=1, max_size=2) as pool:
        resources = connections_of(InstallerSettings(dsn=installer, runtime=tmp_path), pool)
        assert await recover_references(machine, resources)
        assert await db.fetchval("SELECT reference_admission_state FROM reader_2_0_0.reference_admissions") == "held"
        prepare_restore = ReferenceRestore(UUID(ORG), installation, uuid4(), None)
        held = await machine.run(INSTALLER, PrepareReferenceRestoreAction(), PrepareReferenceRestoreParams(
            restore=prepare_restore,
        ), {REGISTRY: store})
        previous = await first.inspect(held.scopes[0][1])
        await db.execute("""UPDATE reader_1_0_0.reference_admissions SET reference_admission_state='open',
             maintenance_operation_id=NULL, admission_epoch=1""")
        assert await recover_references(machine, resources, replace(prepare_restore, previous=previous, operation=uuid4()))
        assert await db.fetchval("SELECT reference_admission_state FROM reader_1_0_0.reference_admissions") == "open"
        assert await db.fetchval("SELECT admission_epoch FROM reader_1_0_0.reference_admissions") > previous.epoch
        await db.execute("DELETE FROM reader_1_0_0.reference_targets WHERE organization_id=$1", ORG)
        assert not await recover_references(machine, resources, replace(prepare_restore, previous=previous, operation=uuid4()))
        assert await db.fetchval("SELECT reference_admission_state FROM reader_1_0_0.reference_admissions") == "held"


@pytest.mark.parametrize("database", ["legacy", "compatible"], indirect=True)
async def test_reference_switch_preserves_event_checks_and_replaces_only_the_verified_inactive_organization(
    database, tmp_path, request,
):
    legacy = request.node.callspec.params["database"] == "legacy"
    db = await observer(database)
    installer = database["postgres"].replace("://postgres:", "://maxitor_installer:")
    store = PluginRegistryStorage(connection_params=installer)
    machine = EventMachine().machine
    runtime = PluginRuntimeStorage(tmp_path, installer)
    password = database["postgres"].split("@")[0].rsplit(":", 1)[1]
    try:
        installation, source, target = await prepare(database, db)
        await db.execute("UPDATE plugin_version SET sha256=$2 WHERE id=$1", source, "a"*64)
        await store.open()
        for number, release in ((1, source), (2, target)):
            if number == 1 and legacy:
                continue
            await db.execute("INSERT INTO plugin_reference_targets VALUES($1,$2,'entry',1,now(),NULL)", uuid4(), release)
            schema = f"reader_{number}_0_0"
            user = "plg_" + schema
            runtime.write_env(schema, user, password, "local-test")
            await db.execute(f"""CREATE ROLE {user} LOGIN PASSWORD '{password}';
                ALTER ROLE {user} SET search_path={schema}; SET ROLE maxitor_installer; SET search_path TO {schema}""")
            for statement in reference_statements(("owner",)):
                await db.execute(statement)
            await db.execute(f"""GRANT USAGE ON SCHEMA {schema} TO {user};
                GRANT SELECT ON ALL TABLES IN SCHEMA {schema} TO {user};
                GRANT INSERT ON reference_targets TO {user}; RESET ROLE; SET search_path TO app,ext_events""")
        lifetime = uuid4()
        if not legacy:
            async with store.transaction():
                await store.activate_references("reader_1_0_0", ("owner",), ORG, str(installation), CURRENT)
            await db.execute("""INSERT INTO reader_1_0_0.reference_targets
                 (id,organization_id,owner_organization_plugin_id,target_type,target_key,created_at)
                 VALUES ($1,$2,$3,'entry','7',now())""", lifetime, ORG, installation)
        calls = []

        async def observe(scope):
            calls.append("inventory")
            assert not store._require_connection().is_in_transaction()
            return ReferenceDomainInventoryResult(scope=scope, targets=(("entry", "7"),))

        async def pause():
            calls.append("pause")
            return True

        async def finish(switched):
            calls.append(("finished", switched))

        first = ReferenceBackend(machine, runtime, "reader_1_0_0", source, "a"*64) if not legacy else None
        second = ReferenceBackend(machine, runtime, "reader_2_0_0", target, "b"*64, observe)
        resources = {}
        async with service(database, resources=resources) as client:
            assert (await client.submit([offered("Renamed")])).status_code == 200

            async def switch(operation, previous, selected, *, drain=False):
                params = HandoverParams(
                    organization=ORG, installation=installation, source=previous.release if previous else source,
                    target=selected.release, digest=selected.digest,
                )
                sender = Sender("io.test.reader/1", client)
                transfer = reference_transfer(
                    operation, previous, selected, drain_legacy=pause if drain else None, still_drained=pause, finish=finish,
                )
                control = HandoverController(params, sender.owner, WriterHandover(sender), 2, references=transfer)
                return await machine.run(INSTALLER, ControlledHandoverAction(), params, {
                    REGISTRY: store, "event_intake": resources["intake"], "handover": control,
                })

            # Event compatibility must be decided before the legacy writer can be paused.
            assert (await switch(uuid4(), first, second)).blocked == {"Renamed": 1}
            assert not calls
            await subscribe(db, target, "Renamed", ordinal=1)
            if legacy:
                with pytest.raises(ValueError, match="not drained"):
                    await switch(uuid4(), first, second)
            assert (await switch(uuid4(), first, second, drain=True)).switched
            assert await db.fetchval("SELECT count(*) FROM reader_2_0_0.reference_targets WHERE organization_id=$1", ORG) == 1
            if first:
                await verify_rollback(db, switch, first, second, lifetime)
                await verify_recovery(db, installer, tmp_path, machine, store, installation, first)
            else:
                assert calls.count("inventory") == 2
            assert await db.fetchval("SELECT total FROM reader_2_0_0.effects WHERE organization_id=$1", BIRCH) == 99
            assert await db.fetchval("SELECT count(*) FROM event_deliveries WHERE resolved_at IS NULL") == 1
    finally:
        await store.close()
        await db.close()


def removal_inventory(row, operation, **observations):
    roles = tuple(role for role, declarations in (
        ("owner", row.references.targets), ("consumer", row.references.uses),
    ) if declarations)
    participant = ReferenceParticipant(
        UUID(row.organization), UUID(row.installation), UUID(row.version_id), row.digest, row.period, roles,
    )
    return ReferenceInventory(participant, 3, operation, history="e" * 64, **observations)


def removal_link(owner, consumer):
    from maxitor_plugin_sdk.references.reference_link_evidence import ReferenceLinkEvidence

    return ReferenceLinkEvidence(
        UUID(owner.installation), UUID(consumer.installation),
        ReferenceObject(type="card", key="private-card", lifetime=uuid4()),
        ReferenceObject(type="entry", key="private-entry", lifetime=uuid4()),
        "attachment", uuid4(), "hidden-slot", uuid4(), uuid4(),
    )


@pytest.mark.parametrize("endpoint", ["owner", "consumer"])
async def test_removal_projects_verified_reference_evidence_to_the_disappearing_endpoint(endpoint):
    operation = uuid4()
    consumer = replace(CONSUMER, state="disabled")
    candidate = replace(OWNER if endpoint == "owner" else consumer, state="removing")
    owner, client = (removal_inventory(row, operation) for row in (OWNER, consumer))
    link = removal_link(OWNER, consumer)
    saved = replace(client, attachments=(link,), live=(link.generation,))
    protection = replace(owner, protections=(link,), live=(link.generation,))

    async def decide(*proofs):
        answer = await change(
            "remove", candidate, OWNER, consumer, operation_id=operation, inventories=proofs,
            epochs=tuple((p.participant.installation_id, 3) for p in (owner, client)),
        )
        assert "private" not in repr(answer) and "hidden-slot" not in repr(answer)
        return answer.reason

    assert not await decide(replace(owner, targets=(link.target,)), client)
    assert not await decide(replace(owner, terminal=(link.generation,)), replace(client, terminal=(link.generation,)))
    assert await decide(owner, replace(client, pending_links=(link,))) == "reference_in_use"
    assert await decide(protection, saved) == "reference_in_use"
    assert await decide(protection, replace(client, pending=(link.operation,), pending_links=(link,))) == "reference_in_use"
    assert await decide(protection, replace(client, pending_links=(link,), releases=(link.generation,))) == "reference_release_pending"
    assert await decide(protection, replace(saved, attachments=(replace(link, relation="changed"),))) == "reference_unverified"
    assert await decide(owner, replace(client, epoch=4)) == "reference_unverified"
    assert await decide(owner, replace(client, participant=replace(client.participant, roles=("owner",)))) == "reference_unverified"
    assert await decide(protection) == "reference_unverified"
    assert await decide(owner, owner, client) == "reference_unverified"


async def test_removal_preserves_an_unrelated_pair_on_a_shared_owner():
    survivor = replace(CONSUMER, passport_id="test.second", installation=str(uuid4()), version_id=str(uuid4()))
    operation = uuid4()
    link = removal_link(OWNER, survivor)
    owner = removal_inventory(OWNER, operation, protections=(link,), live=(link.generation,))
    consumer = removal_inventory(CONSUMER, operation)
    peer = removal_inventory(survivor, operation, attachments=(link,), live=(link.generation,))
    rows = (OWNER, CONSUMER, survivor)

    async def decide(*inventories):
        return await change(
            "remove", replace(CONSUMER, state="removing"), *rows, inventories=inventories, operation_id=operation,
            epochs=tuple((p.participant.installation_id, p.epoch) for p in inventories),
        )

    assert (await decide(owner, consumer, peer)).allowed
    step = uuid4()
    assert not (await decide(owner, consumer, replace(peer, pending=(step,)))).allowed
    related = replace(peer, pending=(step,), pending_generations=((step, link.generation),))
    assert (await decide(owner, consumer, related)).allowed
    assert not (await decide(owner, consumer, replace(related, pending_generations=((step, uuid4()),)))).allowed
    assert not (await decide(owner, consumer)).allowed
    assert not (await decide(owner, consumer, replace(peer, attachments=()))).allowed
    replacement = removal_link(OWNER, CONSUMER)
    assert not (await decide(owner, replace(consumer, pending_links=(replacement,)), peer)).allowed


async def removal_backend(database, tmp_path, row, name, *, separate=False):
    """Build a real release login with a schema in the registry database or its own database."""
    import asyncpg

    admin = database["postgres"]
    password = admin.split("@")[0].rsplit(":", 1)[1]
    user = "plg_" + name
    connect = await asyncpg.connect(admin)
    try:
        if separate:
            await connect.execute(f"CREATE DATABASE {name}")
            await connect.close()
            admin = admin.rsplit("/", 1)[0] + "/" + name
            connect = await asyncpg.connect(admin)
        await connect.execute(f"""CREATE ROLE {user} LOGIN PASSWORD '{password}';
            CREATE SCHEMA {name}; ALTER ROLE {user} SET search_path = {name}; SET search_path = {name}""")
        party = removal_inventory(row, uuid4()).participant
        for statement in reference_statements(party.roles):
            await connect.execute(statement)
        await connect.execute("""INSERT INTO reference_admissions
            (id,organization_id,organization_plugin_id,reference_admission_state,admission_epoch,created_at)
            VALUES ($1,$2,$3,'open',1,now())""", uuid4(), party.organization_id, party.installation_id)
        await connect.execute(f"GRANT USAGE ON SCHEMA {name} TO {user}; GRANT SELECT ON ALL TABLES IN SCHEMA {name} TO {user}")
        if separate:
            await connect.execute(f"GRANT UPDATE ON reference_admissions TO {user}")
        runtime = PluginRuntimeStorage(tmp_path / name, admin)
        runtime.write_env(name, user, password, "test-only")
        return ReferenceBackend(EventMachine().machine, runtime, name, party.release_id, party.digest), party
    finally:
        await connect.close()


async def test_removal_reads_open_gate_on_the_exact_guard_backend(database, tmp_path):
    backend, party = await removal_backend(database, tmp_path, OWNER, "review_gate")
    operation = uuid4()
    scope = ReferenceDomainInventoryParams(participant=party, epoch=1, operation_id=operation)
    registry = PluginRegistryStorage(connection_params=database["postgres"])
    proof = await backend.observe(scope)
    assert proof.epoch == 1 and proof.operation_id == operation and proof.history
    async with registry.removal_session(party.organization_id, operation, (party.installation_id,)) as held:
        async with asyncio.timeout(2):
            assert await backend.observe(scope, guard_pid=held.removal_pid) == proof
            for bad in (scope.model_copy(update={"operation_id": uuid4()}), scope.model_copy(update={"epoch": 2})):
                with pytest.raises(ValueError):
                    await backend.observe(bad, guard_pid=held.removal_pid)
            with pytest.raises(ValueError):
                await backend.observe(scope, guard_pid=1)
    async with registry.removal_session(party.organization_id, operation, (uuid4(),)) as other:
        with pytest.raises(ValueError):
            await backend.observe(scope, guard_pid=other.removal_pid)
    assert await backend.observe(scope) == proof


async def test_removal_separate_stores_unwind_and_recover_with_exact_admission(database, tmp_path, monkeypatch):
    from maxitor.plugin_installer.removal_reference_holds import RemovalReferenceHolds

    first = await removal_backend(database, tmp_path, OWNER, "isolated_catalog", separate=True)
    second = await removal_backend(database, tmp_path, CONSUMER, "isolated_board", separate=True)
    bindings = sorted((first, second), key=lambda pair: pair[1].installation_id)
    (a, pa), (b, pb) = bindings
    operation = uuid4()
    holds = RemovalReferenceHolds(operation, tuple(reversed(bindings)))
    epoch, preview = await a.observe_separate(pa, operation)
    assert epoch == preview.epoch == 1 and preview.participant == pa
    with pytest.raises(ValueError):
        await a.observe_separate(pa, operation, expected_epoch=1)
    assert (await a.gate(pa)).admission_epoch == 1
    original = ReferenceBackend.reserve
    acquired = []

    async def lost(self, scope):
        acquired.append(scope.participant.installation_id)
        epoch = await original(self, scope)
        if self == b:
            raise ConnectionError("lost reply after commit")
        return epoch

    with monkeypatch.context() as patch:
        patch.setattr(ReferenceBackend, "reserve", lost)
        with pytest.raises(ConnectionError):
            await holds.acquire()
    assert acquired == [pa.installation_id, pb.installation_id]
    assert all(gate.state.current_state == "open" for gate in (await a.gate(pa), await b.gate(pb)))
    # An unrelated maintenance operation is never released by the removal workflow.
    unrelated = ReferenceDomainInventoryParams(participant=pb, operation_id=uuid4(), epoch=3)
    await b.reserve(unrelated)
    with pytest.raises(ValueError):
        await holds.acquire()
    assert (await a.gate(pa)).state.current_state == "open"
    assert (await b.gate(pb)).maintenance_operation_id == unrelated.operation_id
    await b.resume(unrelated.model_copy(update={"epoch": 4}))
    scopes = await holds.acquire()
    assert all(p.operation_id == operation and p.epoch == 6 for p in scopes)
    with pytest.raises(ValueError):
        await a.observe_separate(pa, uuid4(), expected_epoch=scopes[0].epoch)
    with pytest.raises(ValueError):
        await a.observe_separate(pa, operation, expected_epoch=scopes[0].epoch - 1)
    assert (await a.observe_separate(pa, operation, expected_epoch=scopes[0].epoch))[1].participant == pa
    assert (await b.inspect(scopes[1])).participant == pb
    # Only the registry rows are simulated. The recovery guards and both participant logins are real.
    from types import SimpleNamespace

    async def current(store, org, installation):
        assert store.removal_pid and org == pa.organization_id
        party = pa if installation == pa.installation_id else pb
        return SimpleNamespace(
            plugin_id=str(party.release_id), plugin_version_id=str(party.release_id), created_at=party.period,
            updated_at=None, state=SimpleNamespace(current_state="disabled" if party == pa else "removing"),
        )

    async def releases(store, key):
        assert key == str(pa.release_id)
        return [SimpleNamespace(id=key, sha256=pa.digest, deployed_at=pa.period)]

    monkeypatch.setattr(PluginRegistryStorage, "removal_installation", current)
    monkeypatch.setattr(PluginRegistryStorage, "removal_releases", releases)
    registry = PluginRegistryStorage(connection_params=database["postgres"])
    restarted = RemovalReferenceHolds(operation, tuple(bindings))
    await restarted.recover_from_registry(registry)
    await restarted.recover_from_registry(registry)
    assert (await a.gate(pa)).state.current_state == "open"
    assert (await b.gate(pb)).maintenance_operation_id == operation
    with pytest.raises(ValueError):
        await b.resume(scopes[1].model_copy(update={"epoch": 4}))
    assert (await b.gate(pb)).admission_epoch == 6
