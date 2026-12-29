"""Every recovery proof comes from the consumer database after a simulated restart."""

import asyncio
from uuid import uuid4

import pytest
from maxitor_plugin_sdk import references as sdk

from tests.reference_consumer_fixture import contract as contract
from tests.reference_consumer_fixture import reference_database as reference_database
from tests.reference_owner_fixture import Owner
from tests.test_handled_events import dsn as dsn

pytestmark = pytest.mark.asyncio


@pytest.mark.parametrize("lost", ["reserve", "confirm", "cancel", "release"])
async def test_reply_loss_recovers_after_restart_without_repeating_the_business_edit(contract, lost):
    contract.lose.add(lost)
    if lost in ("reserve", "cancel"):
        if lost == "cancel":
            contract.lose.add("reserve")
        with pytest.raises(sdk.ReferenceRefusalError):
            await contract.run(contract.params())
    else:
        await contract.run(contract.params())
        if lost == "release":
            await contract.run(contract.params(kind="detach", version=1))
    await contract.due(restart=True)
    await contract.due()
    assert not contract.lose
    assert len(await contract.current()) == len(await contract.holds()) == int(lost == "confirm")
    assert await contract.db.fetchval(
        "SELECT count(*) FROM reference_steps WHERE organization_id=$1 AND acknowledged_at IS NULL", contract.owner.org,
    ) == 0


@pytest.mark.parametrize("last", ["replace", "detach"])
async def test_later_removal_satisfies_delayed_confirmation_only_with_proof(contract, last):
    seven = await contract.run(contract.params())
    await contract.due()
    contract.offline.add("confirm")
    eight = await contract.run(contract.params(kind="replace", version=1, target=contract.other))
    assert {row[0] for row in await contract.holds()} == {seven.generation, eight.generation}
    contract.offline.clear()
    final = await contract.run(contract.params(kind=last, version=2))
    await contract.db.execute(
        "UPDATE reference_operations SET next_retry_at=now() + interval '1 hour' WHERE id=$1", eight.operation_id
    )
    for _ in range(2):
        await contract.bindings.recovery.run_once()
    assert (eight.generation, contract.other.lifetime) not in await contract.holds()
    await contract.due(restart=True)
    await contract.due()
    expected = {(final.generation, contract.target.lifetime)} if last == "replace" else set()
    assert await contract.holds() == expected


async def test_detach_is_local_during_outage_and_service_does_not_save_from_a_reservation(contract):
    first = await contract.run(contract.params())
    contract.offline.update(("resolve", "reserve", "release"))
    await contract.run(contract.params(kind="detach", version=1))
    assert not await contract.current()
    assert await contract.holds() == {(first.generation, contract.target.lifetime)}
    for _ in range(7):
        await contract.due()
    before = len(contract.calls)
    await contract.due()
    assert len(contract.calls) == before
    contract.offline.clear()
    await contract.due(retry=True)
    assert not await contract.holds()


async def test_expired_claim_cannot_finish_a_newer_worker_attempt(contract):
    contract.offline.add("confirm")
    saved = await contract.run(contract.params())
    await contract.db.execute(
        "UPDATE reference_steps SET claim_id=$1,claim_expires_at=now()-interval '1 second' "
        "WHERE reference_operation_id=$2 AND acknowledged_at IS NULL", old := uuid4(), saved.operation_id,
    )
    contract.offline.clear()
    await asyncio.gather(contract.bindings.recovery.run_once(retry=True), contract.bindings.recovery.run_once(retry=True))
    assert await contract.db.fetchval(
        "SELECT count(*) FROM reference_steps WHERE reference_operation_id=$1 AND (claim_id=$2 OR acknowledged_at IS NULL)",
        saved.operation_id, old,
    ) == 0
    assert await contract.holds() == {(saved.generation, contract.target.lifetime)}


async def test_process_loss_before_local_save_cancels_instead_of_saving_later(contract):
    async def disappear():
        raise asyncio.CancelledError
    contract.gate = disappear
    with pytest.raises(asyncio.CancelledError):
        await contract.run(contract.params())
    assert len(await contract.holds()) == 1 and not await contract.current()
    await contract.due(restart=True)
    assert not await contract.holds() and not await contract.current()


@pytest.mark.parametrize("substitution", [{"state": "cancelled"}, {"generation": str(uuid4())}, {"state": "released"}])
async def test_wrong_or_unproved_reply_never_allows_an_earlier_release(contract, substitution):
    before = await contract.run(contract.params())
    await contract.due()
    replacement = await contract.run(contract.params(kind="replace", version=1, target=contract.other))
    contract.forge = substitution
    await contract.due()
    await contract.due(restart=True)
    assert {item[0] for item in await contract.holds()} == {before.generation, replacement.generation}
    contract.forge = None
    await contract.due()
    await contract.due()
    assert await contract.holds() == {(replacement.generation, contract.other.lifetime)}


async def test_a_dead_owner_does_not_block_an_unrelated_generation_or_another_owner(contract):
    peer = contract.alternate = Owner(contract.dsn)
    peer.org, peer.consumer, peer.member = contract.owner.org, contract.owner.consumer, contract.owner.member
    await contract.db.execute("INSERT INTO active_writers VALUES($1,$2,$3,'enabled',$4)", peer.org, peer.owner, peer.release, peer.period)
    await contract.db.execute(
        "INSERT INTO reference_admissions (organization_id,id,organization_plugin_id,admission_epoch,reference_admission_state,created_at)"
        " VALUES($1,$2,$3,1,'open',now())", peer.org, uuid4(), peer.owner,
    )
    async with peer.transaction() as store:
        await store.create_reference_target(peer.target(peer.targets[0]))
    blocked = await contract.run(contract.params())
    healthy = await contract.run(contract.params(slot=contract.second, target=peer.targets[0], owner="io.test.alternate"))
    contract.fail_owner = contract.owner.owner
    contract.offline.add("confirm")
    await contract.due()
    rows = await contract.db.fetch(
        "SELECT reference_attachment_id,protected_reference_state FROM protected_references WHERE organization_id=$1", peer.org
    )
    assert dict(rows) == {blocked.generation: "reserved", healthy.generation: "confirmed"}
    contract.offline.clear()
    await contract.due()
    assert len(await contract.holds()) == 2


async def test_only_the_locked_claim_can_acknowledge_a_response(contract):
    result = await contract.run(contract.params())
    row = await contract.db.fetchrow(
        "UPDATE reference_steps SET claim_id=$1,claim_expires_at=now()+interval '1 minute' "
        "WHERE reference_operation_id=$2 AND reference_step_code='confirm' RETURNING id", current := uuid4(), result.operation_id,
    )
    store = contract.session()
    await store.open()
    try:
        await store.begin()
        accepted = await store.acknowledge_reference_step(contract.owner.org, result.operation_id, row["id"], uuid4(), None, None)
        await store.commit()
    finally:
        await store.close()
    assert not accepted
    assert await contract.db.fetchval("SELECT claim_id FROM reference_steps WHERE id=$1", row["id"]) == current


@pytest.mark.parametrize("when", ["claim", "settlement"])
async def test_recovery_keeps_its_original_consumer_even_if_the_release_is_reinstalled(contract, monkeypatch, when):
    result = await contract.run(contract.params())
    org, release = contract.owner.org, contract.authority.release
    initial = sdk.ReferenceConsumerStorage.lock_write_selection
    calls = []

    async def before_lock(store, organization):
        calls.append(organization)
        if len(calls) == (1 if when == "claim" else 2):
            await contract.db.execute(
                "UPDATE active_writers SET installation_id=$1 WHERE organization_id=$2 AND release_id=$3", uuid4(), org, release,
            )
        return await initial(store, organization)

    monkeypatch.setattr(sdk.ReferenceConsumerStorage, "lock_write_selection", before_lock)
    assert await contract.due() == 0
    assert len(calls) == (1 if when == "claim" else 2)
    row = await contract.db.fetchrow(
        "SELECT claim_id, acknowledged_at FROM reference_steps WHERE organization_id=$1"
        " AND reference_attachment_id=$2 AND reference_step_code='confirm'", org, result.generation,
    )
    assert row["acknowledged_at"] is None
    assert (row["claim_id"] is None) == (when == "claim")
