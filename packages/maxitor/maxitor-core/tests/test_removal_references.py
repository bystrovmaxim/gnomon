"""Verify removal evidence and recovery under the held reference admission."""

import asyncio
from dataclasses import replace
from uuid import UUID, uuid4

import pytest
from maxitor.core.plugins.storage.plugin_registry_storage import PluginRegistryStorage
from maxitor.core.plugins.storage.plugin_runtime_storage import PluginRuntimeStorage
from maxitor.plugin_installer.handover import ReferenceBackend
from maxitor_plugin_sdk.events.machine import EventMachine
from maxitor_plugin_sdk.plugin_schema import reference_statements
from maxitor_plugin_sdk.references import ReferenceObject
from maxitor_plugin_sdk.references.reference_domain_inventory import ReferenceDomainInventoryParams
from maxitor_plugin_sdk.references.reference_inventory import ReferenceInventory
from maxitor_plugin_sdk.references.reference_participant import ReferenceParticipant

from tests.events_host.fixtures import database as database
from tests.events_host.fixtures import packaged as packaged
from tests.test_reference_lifecycle import CONSUMER, OWNER, change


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
