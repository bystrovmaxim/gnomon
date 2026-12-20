"""Real owner decisions, nested transactions and both orders of the first attachment races."""

import asyncio
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from unittest.mock import Mock
from uuid import uuid4

import asyncpg
import pytest
import pytest_asyncio
from maxitor_plugin_sdk.references import (
    OWNER,
    OWNER_ENTITIES,
    CancelReferenceAction,
    CancelReferenceParams,
    ConfirmReferenceAction,
    ConfirmReferenceParams,
    GuardReferenceRemovalAction,
    GuardReferenceRemovalParams,
    OpenReferenceTargetAction,
    OpenReferenceTargetParams,
    ReadReferenceCandidatesAction,
    ReadReferenceCandidatesParams,
    ReadReferenceSourceVisibilityAction,
    ReadReferenceSourceVisibilityParams,
    ReferenceAccessParams,
    ReferenceAccessResult,
    ReferenceBody,
    ReferenceCandidate,
    ReferenceCandidatesRequest,
    ReferenceObject,
    ReferenceOwnerStorage,
    ReferenceOwnerStorageWrapper,
    ReferencePanel,
    ReferenceRefusalError,
    ReferenceSettlement,
    ReferenceSlot,
    ReferenceSourceAccessParams,
    ReferenceSourceAccessResult,
    ReferenceSourcesRequest,
    ReferenceStatusAction,
    ReferenceStatusParams,
    ReferenceStatusRequest,
    ReferenceTargetCoreEntity,
    ReferenceTargetRequest,
    ReferenceUser,
    ReleaseReferenceAction,
    ReleaseReferenceParams,
    ReserveReferenceAction,
    ReserveReferenceParams,
    ResolveReferenceTargetAction,
    ResolveReferenceTargetParams,
    VerifiedReferenceScope,
    register_reference_routes,
)
from maxitor_plugin_sdk.references.reference_bindings_controller import BINDINGS, ReferenceBindingsController
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain
from maxitor_plugin_sdk.roles import MemberRole, ServiceRole

from aoa.action_machine.context.context import Context
from aoa.action_machine.context.user_info import UserInfo
from aoa.action_machine.exceptions.transaction_prohibited_error import TransactionProhibitedError
from aoa.action_machine.graph.node_graph_coordinator_factory import create_node_graph_coordinator
from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.resources.per_call_connection import PerCallConnection
from aoa.action_machine.resources.postgres import PostgresStorage
from aoa.action_machine.resources.sql.sql_storage_wrapper import SqlStorageWrapper
from aoa.action_machine.runtime.action_product_machine import ActionProductMachine
from aoa.action_machine.runtime.tools_box import ToolsBox
from tests.test_handled_events import dsn as dsn
from tests.test_reference_passport import OWNER as OWNER_PASSPORT

pytestmark = pytest.mark.asyncio

@meta(description="Only the two published test keys are readable", domain=ReferencesDomain)
@check_roles(MemberRole)
@connection(ReferenceOwnerStorageWrapper, key=OWNER, description="Read without opening another connection")
class ExampleAccessAction(BaseAction[ReferenceAccessParams, ReferenceAccessResult]):
    @summary_aspect("Resolve the test publication under the member's current permissions")
    async def access_summary(self, params: ReferenceAccessParams, state: BaseState, box: ToolsBox, connections: Connections) -> ReferenceAccessResult:
        assert isinstance(connections[OWNER], ReferenceOwnerStorageWrapper)
        panel = ReferencePanel(path="/items/demo", query={"focus": params.target_key}) if params.purpose == "open" else None
        return ReferenceAccessResult(allowed=params.target_key in ("team/7", "team%2F7"), panel=panel)


@meta(description="One readable task in the test consumer", domain=ReferencesDomain)
@check_roles(MemberRole)
@connection(ReferenceOwnerStorageWrapper, key=OWNER, description="Read the consumer's local database")
class ExampleSourceAction(BaseAction[ReferenceSourceAccessParams, ReferenceSourceAccessResult]):
    @summary_aspect("Read the test title only if this member can still see its source")
    async def source_summary(self, params: ReferenceSourceAccessParams, state: BaseState, box: ToolsBox, connections: Connections) -> ReferenceSourceAccessResult:
        assert isinstance(connections[OWNER], ReferenceOwnerStorageWrapper)
        if params.candidate.source.key != "42":
            raise ReferenceRefusalError("not_found", 404)
        return ReferenceSourceAccessResult(title="Brief")


@pytest.fixture(scope="module")
def database(dsn):
    from maxitor_plugin_sdk.plugin_schema import reference_statements

    async def create():
        db = await asyncpg.connect(dsn)
        try:
            for statement in reference_statements(("owner",)):
                await db.execute(statement)
        finally:
            await db.close()

    asyncio.run(create())
    return dsn


class Owner:
    def __init__(self, url):
        self.url = url
        self.machine = ActionProductMachine(graph_coordinator=create_node_graph_coordinator())
        self.org, self.owner, self.consumer, self.member = (uuid4() for _ in range(4))
        self.targets = tuple(ReferenceObject(type="item", key=key, lifetime=uuid4()) for key in ("team/7", "team%2F7"))
        self.request = ReferenceBody(
            operation_id=uuid4(),
            generation=uuid4(),
            source=ReferenceObject(type="task", key="42", lifetime=uuid4()),
            target=self.targets[0],
            relation="attachment",
            slot=ReferenceSlot(id=uuid4(), key="brief", version=0),
        )
        self.bindings = ReferenceBindingsController(
            targets={"item": ExampleAccessAction}, panels=("/items/{id}",),
            sources={"task": ExampleSourceAction}, uses=(("task", "attachment", "item"),),
        )

    def session(self):
        return ReferenceOwnerStorage(connection_params=self.url)

    @asynccontextmanager
    async def transaction(self):
        store = self.session()
        await store.open()
        try:
            await store.begin()
            yield store
            await store.commit()
        except BaseException:
            await store.rollback()
            raise
        finally:
            await store.close()

    async def call(self, purpose, data, *, consumer=None, signed=None):
        action, model = {
            "reserve": (ReserveReferenceAction, ReserveReferenceParams),
            "confirm": (ConfirmReferenceAction, ConfirmReferenceParams),
            "release": (ReleaseReferenceAction, ReleaseReferenceParams),
            "cancel": (CancelReferenceAction, CancelReferenceParams),
            "resolve": (ResolveReferenceTargetAction, ResolveReferenceTargetParams),
            "open": (OpenReferenceTargetAction, OpenReferenceTargetParams),
            "status": (ReferenceStatusAction, ReferenceStatusParams),
            "candidates": (ReadReferenceCandidatesAction, ReadReferenceCandidatesParams),
            "sources": (ReadReferenceSourceVisibilityAction, ReadReferenceSourceVisibilityParams),
        }[purpose]
        moment = datetime.now(UTC)
        member = purpose in ("open", "resolve", "reserve", "candidates", "sources")
        scope = VerifiedReferenceScope(
            purpose=purpose, organization_id=self.org, user_id=self.member if member else None,
            owner_organization_plugin_id=self.owner, owner_release_id=uuid4(), owner_period=moment,
            consumer_organization_plugin_id=None if purpose == "candidates" else consumer or self.consumer,
            consumer_release_id=None if purpose == "candidates" else uuid4(),
            consumer_period=None if purpose == "candidates" else moment, request_digest="a"*64,
        )
        ctx = Context(user=ReferenceUser(
            organization="atlas", user_id=str(self.member) if member else "plugin:test.consumer",
            roles=(MemberRole,) if member else (ServiceRole,), reference_scope=scope, reference_input=signed or data,
        ))
        store = self.session()
        await store.open()
        try:
            connections = {OWNER: store}
            if purpose != "status":
                connections[BINDINGS] = self.bindings
            return await self.machine.run(ctx, action(), model.model_validate(data.model_dump()), connections)
        finally:
            await store.close()

    def settlement(self, outcome):
        data = self.request.model_dump()
        if outcome == "removed":
            data.update(operation_id=uuid4(), slot=self.request.slot.model_copy(update={"version": 1}))
        return ReferenceSettlement(
            **data,
            originating_operation_id=self.request.operation_id,
            outcome=outcome,
            resulting_slot_version={"saved": 1, "removed": 2, "cancelled": None}[outcome],
        )

    def target(self, target):
        return ReferenceTargetCoreEntity.partial(
            id=target.lifetime, organization_id=self.org, owner_organization_plugin_id=self.owner,
            target_type=target.type, target_key=target.key, created_at=datetime.now(UTC), updated_at=None, closed_at=None,
        )

    async def guard(self, store, targets):
        return await self.machine.run(
            Context(user=UserInfo(user_id=str(self.member), roles=(MemberRole,))),
            GuardReferenceRemovalAction(),
            GuardReferenceRemovalParams(organization_id=self.org, owner_organization_plugin_id=self.owner,
                                        target_type="item", targets=targets, changed_at=datetime.now(UTC)),
            {OWNER: ReferenceOwnerStorageWrapper(store)},
        )


@pytest_asyncio.fixture
async def owner(database):
    case = Owner(database)
    db = await asyncpg.connect(database)
    await db.execute(
        "INSERT INTO reference_admissions (organization_id,id,organization_plugin_id,admission_epoch,"
        "reference_admission_state,maintenance_operation_id,created_at,updated_at)"
        " VALUES($1,$2,$3,1,'open',NULL,now(),NULL)",
        case.org, uuid4(), case.owner,
    )
    await db.close()
    async with case.transaction() as store:
        for target in case.targets:
            await store.create_reference_target(case.target(target))
    return case


async def test_nested_wrappers_share_one_transaction_and_never_own_it(owner):
    assert ReferenceOwnerStorage.__bases__ == (PostgresStorage,)
    assert ReferenceOwnerStorageWrapper.__bases__ == (SqlStorageWrapper,)
    assert ReferenceOwnerStorage._entities_info == ReferenceOwnerStorageWrapper._entities_info == OWNER_ENTITIES
    store = owner.session()
    await store.open()
    try:
        await store.begin()
        wrapped = store
        for _ in range(2):
            wrapped = wrapped.get_wrapper_class()(wrapped)
            assert isinstance(wrapped, ReferenceOwnerStorageWrapper)
            for operation in (wrapped.open, wrapped.begin, wrapped.commit, wrapped.rollback, wrapped.close):
                with pytest.raises(TransactionProhibitedError):
                    await operation()
        await owner.guard(wrapped, owner.targets)
        assert not await wrapped.reference_targets(owner.org, owner.owner, "item", tuple(row.key for row in owner.targets))
        await store.rollback()
        assert len(await store.reference_targets(owner.org, owner.owner, "item", tuple(row.key for row in owner.targets))) == 2
    finally:
        await store.close()


async def test_owner_registration_rejects_unknown_and_wrongly_typed_bindings_before_adding_routes(owner):
    adapter = Mock()
    registration = dict(
        passport=OWNER_PASSPORT, auth=Mock(), panels=("/items/{id}",),
        storage=PerCallConnection(factory=owner.session, finalize=lambda store: store.close()),
    )
    for targets in ({}, {"unregistered": ExampleAccessAction}, {"stock_item": ExampleSourceAction}):
        with pytest.raises(ValueError, match="reference access"):
            register_reference_routes(adapter, targets=targets, **registration)
    assert not adapter.mock_calls
    register_reference_routes(adapter, targets={"stock_item": ExampleAccessAction}, **registration)
    assert adapter.get.call_count == 3
    assert adapter.post.call_count == 5


async def test_source_batch_returns_only_visible_links_and_checks_both_installations(owner):
    body = owner.request
    visible = ReferenceCandidate(
        consumer_organization_plugin_id=owner.consumer, source=body.source, relation=body.relation,
        slot_id=body.slot.id, slot_key=body.slot.key, generation=body.generation,
    )
    hidden = visible.model_copy(update={"source": body.source.model_copy(update={"key": "secret"}), "generation": uuid4()})
    unrelated = visible.model_copy(update={"relation": "other", "generation": uuid4()})
    request = ReferenceSourcesRequest(
        owner_organization_plugin_id=owner.owner, target=body.target, candidates=(hidden, unrelated, visible),
    )
    result = await owner.call("sources", request)
    assert [(row.generation, row.title) for row in result.visible] == [(visible.generation, "Brief")]
    with pytest.raises(ReferenceRefusalError, match="not_found"):
        await owner.call("sources", request, consumer=uuid4())
    with pytest.raises(ReferenceRefusalError, match="not_found"):
        await owner.call("sources", request.model_copy(update={"owner_organization_plugin_id": uuid4()}))
    with pytest.raises(ReferenceRefusalError, match="not_found"):
        await owner.call("sources", request, signed=request.model_copy(update={"target": owner.targets[1]}))


async def test_lost_responses_and_terminal_release_cannot_restore_a_hold(owner):
    first = await owner.call("reserve", owner.request)
    assert first.decision == first.state == "reserved"
    assert await owner.call("reserve", owner.request) == first
    with pytest.raises(ReferenceRefusalError, match="reference_operation_conflict"):
        await owner.call("reserve", owner.request.model_copy(update={"target": owner.targets[1]}))
    async with owner.transaction() as store:
        with pytest.raises(ReferenceRefusalError, match="reference_in_use") as denied:
            await owner.guard(store, tuple(reversed(owner.targets)))
        assert denied.value.target_locator
        assert len(await store.reference_targets(owner.org, owner.owner, "item", tuple(row.key for row in owner.targets))) == 2
    candidates = await owner.call("candidates", ReferenceCandidatesRequest(target_locator=denied.value.target_locator))
    assert candidates.target == owner.targets[0]
    assert [item.generation for item in candidates.candidates] == [first.generation]
    saved = owner.settlement("saved")
    confirmed = await owner.call("confirm", saved)
    assert confirmed.state == "confirmed"
    assert await owner.call("confirm", saved) == confirmed
    with pytest.raises(ReferenceRefusalError):
        await owner.call("cancel", owner.settlement("cancelled"))
    release = owner.settlement("removed")
    assert (await owner.call("release", release)).state == "released"
    assert (await owner.call("release", release)).state == "released"
    replay = await owner.call("reserve", owner.request)
    assert (replay.decision, replay.state) == ("reserved", "released")
    late = await owner.call("confirm", saved)
    assert (late.decision, late.state) == ("confirmed", "released")
    status = ReferenceStatusRequest(operation_id=first.operation_id, generation=first.generation, step="confirm")
    assert (await owner.call("status", status)).state == "released"
    with pytest.raises(ReferenceRefusalError, match="not_found"):
        await owner.call("status", status, consumer=uuid4())
    async with owner.transaction() as store:
        await owner.guard(store, owner.targets)


@pytest.mark.parametrize("first", ["reserve", "cancel"])
async def test_cancel_and_reserve_serialize_even_before_any_owner_row(owner, first, monkeypatch):
    entered, second, proceed = asyncio.Event(), asyncio.Event(), asyncio.Event()
    original = ReferenceOwnerStorage.lock_reference_generation
    sessions = []

    async def pause(store, *args):
        sessions.append(await store._fetchval("SELECT pg_backend_pid()"))
        if entered.is_set():
            second.set()
            return await original(store, *args)
        await original(store, *args)
        entered.set()
        await proceed.wait()

    monkeypatch.setattr(ReferenceOwnerStorage, "lock_reference_generation", pause)
    calls = {"reserve": owner.request, "cancel": owner.settlement("cancelled")}
    other = "cancel" if first == "reserve" else "reserve"
    async with asyncio.timeout(10):
        left = asyncio.create_task(owner.call(first, calls[first]))
        await entered.wait()
        right = asyncio.create_task(owner.call(other, calls[other]))
        await second.wait()
        try:
            await wait_for_blocker(owner, sessions, right)
        finally:
            proceed.set()
            a, b = await asyncio.gather(left, right)
    assert a.state == ("reserved" if first == "reserve" else "cancelled")
    assert b.state == "cancelled"
    assert (await owner.call("reserve", owner.request)).state == "cancelled"
    assert (await owner.call("cancel", calls["cancel"])).state == "cancelled"
    async with owner.transaction() as store:
        await owner.guard(store, owner.targets)


async def wait_for_blocker(owner, sessions, waiting):
    observer = await asyncpg.connect(owner.url)
    try:
        async with asyncio.timeout(3):
            while sessions[0] not in await observer.fetchval("SELECT pg_blocking_pids($1)", sessions[1]):
                assert not waiting.done(), "the second writer ran before the first committed"
                await asyncio.sleep(0.01)
    finally:
        await observer.close()


@pytest.mark.parametrize("first", ["reserve", "remove"])
async def test_first_reservation_and_removal_have_only_one_winner(owner, first, monkeypatch):
    held, waiting, proceed = asyncio.Event(), asyncio.Event(), asyncio.Event()
    sessions = []

    def interrupt(name, mine):
        original = getattr(ReferenceOwnerStorage, name)

        async def pause(store, *args):
            sessions.append(await store._fetchval("SELECT pg_backend_pid()"))
            if mine == first:
                result = await original(store, *args)
                held.set()
                await proceed.wait()
                return result
            waiting.set()
            return await original(store, *args)

        monkeypatch.setattr(ReferenceOwnerStorage, name, pause)

    interrupt("reference_target", "reserve")
    interrupt("reference_targets", "remove")

    async def write(kind):
        try:
            if kind == "reserve":
                return (await owner.call("reserve", owner.request)).state
            async with owner.transaction() as store:
                await owner.guard(store, owner.targets)
            return "removed"
        except ReferenceRefusalError as error:
            return error.reason

    async with asyncio.timeout(10):
        winner = asyncio.create_task(write(first))
        await held.wait()
        loser = asyncio.create_task(write("reserve" if first == "remove" else "remove"))
        await waiting.wait()
        try:
            await wait_for_blocker(owner, sessions, loser)
        finally:
            proceed.set()
            pair = await asyncio.gather(winner, loser)
    assert pair == (["reserved", "reference_in_use"] if first == "reserve" else ["removed", "not_found"])


async def test_failure_before_recording_the_decision_rolls_back_the_protection(owner, monkeypatch):
    async def interrupted(store, decision):
        raise RuntimeError("storage unavailable")

    monkeypatch.setattr(ReferenceOwnerStorage, "add_reference_decision", interrupted)
    with pytest.raises(RuntimeError, match="storage unavailable"):
        await owner.call("reserve", owner.request)
    async with owner.transaction() as store:
        assert not await store.reference_protection(owner.org, owner.consumer, owner.request.generation)
        assert not await store.reference_decisions(owner.org, owner.owner, owner.consumer, owner.request.generation)
        await owner.guard(store, owner.targets)


async def test_held_admission_and_invalidated_member_input_never_reserve(owner):
    with pytest.raises(ReferenceRefusalError, match="not_found"):
        await owner.call("reserve", owner.request, signed=owner.request.model_copy(update={"generation": uuid4()}))
    db = await asyncpg.connect(owner.url)
    try:
        await db.execute(
            "UPDATE reference_admissions SET reference_admission_state='held', maintenance_operation_id=$3"
            " WHERE organization_id=$1 AND organization_plugin_id=$2",
            owner.org, owner.owner, uuid4(),
        )
    finally:
        await db.close()
    with pytest.raises(ReferenceRefusalError, match="reference_unavailable"):
        await owner.call("reserve", owner.request)
    with pytest.raises(ReferenceRefusalError, match="reference_unavailable"):
        async with owner.transaction() as store:
            await owner.guard(store, owner.targets)


async def test_selection_opening_and_first_reservation_recheck_lifetime_and_input(owner):
    key = owner.targets[0].key
    select = ReferenceTargetRequest(type="item", key=key, source="task", relation="attachment")
    target = await owner.call("resolve", select)
    assert target.lifetime == owner.targets[0].lifetime
    link = select.model_copy(update={"lifetime": target.lifetime})
    opened = await owner.call("open", link)
    assert opened.panel.path == "/items/demo" and opened.panel.query == {"focus": key}
    with pytest.raises(ReferenceRefusalError, match="not_found"):
        await owner.call("resolve", select, signed=select.model_copy(update={"key": "team%2F7"}))
    with pytest.raises(ReferenceRefusalError, match="not_found"):
        await owner.call("resolve", select.model_copy(update={"key": "secret"}))
    async with owner.transaction() as store:
        await owner.guard(store, owner.targets)
        await store.create_reference_target(owner.target(owner.targets[0].model_copy(update={"lifetime": uuid4()})))
    assert (await owner.call("resolve", select)).lifetime != target.lifetime
    with pytest.raises(ReferenceRefusalError, match="not_found"):
        await owner.call("open", link)
    with pytest.raises(ReferenceRefusalError, match="not_found"):
        await owner.call("reserve", owner.request)
    with pytest.raises(ReferenceRefusalError, match="reference_lifetime_mismatch"):
        async with owner.transaction() as store:
            await owner.guard(store, owner.targets)


async def test_release_before_confirmation_and_replay_with_altered_evidence(owner):
    await owner.call("reserve", owner.request)
    removal = owner.settlement("removed")
    with pytest.raises(ReferenceRefusalError, match="reference_operation_conflict"):
        await owner.call("release", removal.model_copy(update={"originating_operation_id": uuid4()}))
    assert (await owner.call("release", removal)).state == "released"
    assert (await owner.call("confirm", owner.settlement("saved"))).state == "released"
    with pytest.raises(ReferenceRefusalError, match="reference_operation_conflict"):
        await owner.call("release", removal.model_copy(update={"operation_id": uuid4()}))
    async with owner.transaction() as store:
        await owner.guard(store, owner.targets)
