"""A real consumer transaction with a separate authenticated owner over the SDK gateway."""

import asyncio
from datetime import UTC, datetime
from uuid import UUID, uuid4

import asyncpg
import pytest
from maxitor_plugin_sdk import references as sdk
from maxitor_plugin_sdk.roles import MemberRole

from aoa.action_machine.context import Context
from aoa.action_machine.exceptions.handle_error import HandleError
from tests.reference_consumer_fixture import TaskAccessAction, WriteTaskAction
from tests.reference_consumer_fixture import contract as contract
from tests.reference_consumer_fixture import reference_database as reference_database
from tests.test_handled_events import dsn as dsn
from tests.test_reference_passport import CONSUMER as CONSUMER_PASSPORT

pytestmark = pytest.mark.asyncio


async def test_independent_slots_replay_and_read_only_navigation(contract):
    first = contract.params()
    result = await contract.run(first)
    assert result.outcome == "saved" and result.slot_version == 1
    assert (await contract.run(first)).generation == result.generation
    with pytest.raises(sdk.ReferenceRefusalError, match="reference_operation_conflict"):
        await contract.run(first.model_copy(update={"target": contract.other}))
    second = await contract.run(contract.params(slot=contract.second))
    assert second.generation != result.generation
    assert len(await contract.current()) == len(await contract.holds()) == 2
    contract.blocked = True
    opening = contract.params(kind="open", version=1)
    opened = await contract.run(opening)
    assert opened.owner == "stock" and opened.panel.query == {"focus": "team/7"}
    contract.offline.add("open")
    with pytest.raises(sdk.ReferenceRefusalError):
        await contract.run(opening)
    with pytest.raises(sdk.ReferenceRefusalError):
        await contract.run(contract.params(kind="detach", version=1))
    assert len(await contract.current()) == 2


async def test_owner_keys_are_encoded_once_and_invalid_links_never_reserve(contract):
    for command in (
        contract.params(relation="forbidden"), contract.params(owner="fake.publisher"),
        contract.params(target=contract.target.model_copy(update={"lifetime": uuid4()})),
        contract.params(slot=contract.slot.model_copy(update={"key": "secondary"})),
        contract.params(source=contract.source.model_copy(update={"lifetime": uuid4()})),
    ):
        with pytest.raises(sdk.ReferenceRefusalError):
            await contract.run(command)
    assert not any(path.endswith(b"/reserve") for path in contract.calls)
    await contract.run(contract.params())
    await contract.run(contract.params(slot=contract.second, target=contract.other))
    assert any(b"key=team%2F7&" in path for path in contract.calls)
    assert any(b"key=team%252F7&" in path for path in contract.calls)


async def test_source_removal_wins_before_a_prepared_write_can_publish(contract):
    async def remove():
        await contract.run(contract.params(kind="remove"))
    contract.gate = remove
    with pytest.raises(sdk.ReferenceRefusalError):
        await contract.run(contract.params())
    await contract.due()
    assert not await contract.current()
    assert not await contract.holds()


async def test_disjoint_writes_both_win_and_two_replacements_have_one_winner(contract):
    barrier = asyncio.Barrier(2)
    contract.gate = barrier.wait
    await asyncio.gather(contract.run(contract.params()), contract.run(contract.params(slot=contract.second)))
    attempts = [contract.params(kind="replace", version=1, target=contract.other) for _ in range(2)]
    results = await asyncio.gather(*(contract.run(command) for command in attempts), return_exceptions=True)
    assert len([row for row in results if isinstance(row, sdk.ReferenceRefusalError) and row.reason == "reference_slot_conflict"]) == 1
    await contract.due()
    await contract.due()
    assert len(await contract.current()) == len(await contract.holds()) == 2


async def test_failed_domain_save_preserves_the_previous_link(contract):
    current = await contract.run(contract.params())
    fail = contract.params(kind="replace", version=1, target=contract.other, operation_id=UUID(int=1))
    with pytest.raises(sdk.ReferenceRefusalError):
        await contract.run(fail)
    await contract.due()
    assert await contract.holds() == {(current.generation, contract.target.lifetime)}
    assert (await contract.run(contract.params(kind="open", version=1))).panel.query == {"focus": "team/7"}


async def test_source_batch_returns_only_visible_current_links_and_checks_both_installations(contract):
    result = await contract.run(contract.params())
    owner = contract.owner
    visible = sdk.ReferenceCandidate(
        consumer_organization_plugin_id=owner.consumer, source=contract.source, relation="attachment",
        slot_id=contract.slot.id, slot_key=contract.slot.key, generation=result.generation,
    )
    hidden = visible.model_copy(update={"source": contract.source.model_copy(update={"key": "secret"}), "generation": uuid4()})
    unrelated = visible.model_copy(update={"relation": "other", "generation": uuid4()})
    request = sdk.ReferenceSourcesRequest(owner_organization_plugin_id=owner.owner, target=contract.target, candidates=(hidden, unrelated, visible))

    async def inspect(*, consumer=None, installation=None, signed=None):
        moment = datetime.now(UTC)
        scope = sdk.VerifiedReferenceScope(
            purpose="sources", organization_id=owner.org, user_id=owner.member,
            owner_organization_plugin_id=installation or owner.owner, owner_release_id=uuid4(), owner_period=moment,
            consumer_organization_plugin_id=consumer or owner.consumer, consumer_release_id=uuid4(), consumer_period=moment,
            request_digest="b" * 64,
        )
        ctx = Context(user=sdk.ReferenceUser(
            organization="atlas", user_id=str(owner.member), roles=(MemberRole,), reference_scope=scope, reference_input=signed or request,
        ))
        store = contract.session()
        await store.open()
        try:
            return await owner.machine.run(
                ctx, sdk.ReadReferenceSourceVisibilityAction(), sdk.ReadReferenceSourceVisibilityParams.model_validate(request.model_dump()),
                {sdk.CONSUMER: store, sdk.BINDINGS: contract.bindings.controller},
            )
        finally:
            await store.close()
    response = await inspect()
    assert [(row.generation, row.title) for row in response.visible] == [(visible.generation, "Visible task")]
    for changes in (
        {"consumer": uuid4()}, {"installation": uuid4()}, {"signed": request.model_copy(update={"target": owner.targets[1]})},
    ):
        with pytest.raises(sdk.ReferenceRefusalError, match="not_found"):
            await inspect(**changes)
    await contract.run(contract.params(kind="detach", version=1))
    assert not (await inspect()).visible


async def test_invalid_binding_fails_before_lifespan_and_does_not_open_a_database(contract):
    options = dict(
        passport=CONSUMER_PASSPORT, storage=contract.bindings.storage, storage_type=sdk.ReferenceConsumerStorage,
        gateway=contract.gateway, machine=contract.owner.machine, access={"entry": TaskAccessAction}, writes={"entry": WriteTaskAction},
    )
    for wrong in ({"access": {}}, {"writes": {"entry": TaskAccessAction}}, {"access": {"entry": TaskAccessAction, "other": TaskAccessAction}}):
        with pytest.raises(ValueError):
            sdk.ReferenceBindings(**(options | wrong))


async def test_removal_is_atomic_across_all_slots_and_a_rejected_source_is_untouched(contract):
    await contract.run(contract.params())
    await contract.run(contract.params(slot=contract.second))
    before = await contract.holds()
    with pytest.raises(sdk.ReferenceRefusalError):
        await contract.run(contract.params(kind="remove", operation_id=UUID(int=1)))
    assert await contract.holds() == before
    assert len(await contract.current()) == 2
    assert (await contract.run(contract.params(kind="remove"))).outcome == "saved"
    assert not await contract.current()
    await contract.due()
    await contract.due()
    assert not await contract.holds()


async def test_duplicate_detach_never_increments_the_slot_twice(contract):
    first = await contract.run(contract.params())
    clicked = contract.params(kind="detach", version=1)
    one = await contract.run(clicked)
    assert one == await contract.run(clicked)
    assert one.slot_version == 2
    second = await contract.run(contract.params(version=2))
    assert second.generation != first.generation
    await contract.due()
    await contract.due()
    assert await contract.holds() == {(second.generation, contract.target.lifetime)}


async def test_cross_organization_and_other_slot_generation_are_never_accepted(contract):
    first = await contract.run(contract.params())
    second = await contract.run(contract.params(slot=contract.second))
    resource = contract.session()
    await resource.open()
    try:
        assert not await resource.reference_operations(uuid4(), first.operation_id)
        assert not await resource.reference_attachment(contract.owner.org, contract.slot.id, second.generation)
        assert not await resource.reference_operations(contract.owner.org, first.operation_id, generation=second.generation)
        assert not await resource.reference_source(contract.owner.org, uuid4(), contract.source.lifetime)
    finally:
        await resource.close()
    with pytest.raises(asyncpg.ForeignKeyViolationError):
        await contract.db.execute(
            "UPDATE reference_operations SET subject_reference_attachment_id=$1 WHERE id=$2", uuid4(), first.operation_id,
        )


async def test_lost_local_commit_reply_reads_the_durable_operation_once(contract, monkeypatch):
    original = sdk.ReferenceConsumerStorage.commit
    committed = 0
    async def lose_reply(store):
        nonlocal committed
        await original(store)
        committed += 1
        if committed == 2:
            raise HandleError("consumer connection lost after COMMIT")
    monkeypatch.setattr(sdk.ReferenceConsumerStorage, "commit", lose_reply)
    attempted = contract.params()
    result = await contract.run(attempted)
    assert result.outcome == "saved" and result.slot_version == 1
    assert await contract.run(attempted) == result
    await contract.due()
    assert await contract.holds() == {(result.generation, contract.target.lifetime)}
