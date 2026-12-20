"""A real consumer transaction with a separate authenticated owner over the SDK gateway."""

import asyncio
import json
from datetime import UTC, datetime
from uuid import UUID, uuid4

import asyncpg
import httpx
import pytest
import pytest_asyncio
from maxitor_plugin_sdk import references as sdk
from maxitor_plugin_sdk.plugin_schema import reference_statements
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain
from maxitor_plugin_sdk.roles import MemberRole
from pydantic import Field, SecretStr

from aoa.action_machine.context import Context, UserInfo
from aoa.action_machine.exceptions.handle_error import HandleError
from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.resources.per_call_connection import PerCallConnection
from aoa.action_machine.runtime.tools_box import ToolsBox
from tests.test_handled_events import dsn as dsn
from tests.test_reference_owner import Owner
from tests.test_reference_passport import CONSUMER as CONSUMER_PASSPORT
from tests.test_reference_passport import USE

pytestmark = pytest.mark.asyncio


class Member(UserInfo):
    organization: str
    credential: SecretStr = Field(repr=False, exclude=True)


@meta(description="Check whether the requested task still exists", domain=ReferencesDomain)
@check_roles(MemberRole)
@connection(sdk.ReferenceConsumerStorageWrapper, key=sdk.CONSUMER, description="Consumer session")
class TaskAccessAction(BaseAction[sdk.SourceAccessParams, sdk.SourceAccessResult]):
    @summary_aspect("Only the visible test task may be edited")
    async def read_summary(self, params: sdk.SourceAccessParams, state: BaseState, box: ToolsBox, connections: Connections) -> sdk.SourceAccessResult:
        assert isinstance(connections[sdk.CONSUMER], sdk.ReferenceConsumerStorageWrapper)
        return sdk.SourceAccessResult(allowed=params.source.key == "42", title="Visible task")


@meta(description="Commit or reject a test change", domain=ReferencesDomain)
@check_roles(MemberRole)
@connection(sdk.ReferenceConsumerStorageWrapper, key=sdk.CONSUMER, description="Consumer session")
class WriteTaskAction(BaseAction[sdk.WriteReferenceSourceParams, sdk.WriteReferenceSourceResult]):
    @summary_aspect("An explicit test rejection must roll back the entire save")
    async def save_summary(self, params: sdk.WriteReferenceSourceParams, state: BaseState, box: ToolsBox, connections: Connections) -> sdk.WriteReferenceSourceResult:
        assert isinstance(connections[sdk.CONSUMER], sdk.ReferenceConsumerStorageWrapper)
        return sdk.WriteReferenceSourceResult(accepted=params.operation_id.int != 1)


@pytest.fixture(scope="module")
def reference_database(dsn):
    async def setup():
        db = await asyncpg.connect(dsn)
        try:
            for command in reference_statements(("owner", "consumer")):
                await db.execute(command)
        finally:
            await db.close()
    asyncio.run(setup())
    return dsn


class Contract:
    def __init__(self, dsn):
        self.owner = Owner(dsn)
        self.dsn = dsn
        self.target, self.other = self.owner.targets
        self.source = sdk.ReferenceObject(type="entry", key="42", lifetime=uuid4())
        self.slot = sdk.ReferenceSlot(id=uuid4(), key="primary", version=0)
        self.second = sdk.ReferenceSlot(id=uuid4(), key="secondary", version=0)
        self.offline = set()
        self.fail_owner = None
        self.alternate = None
        self.forge = None
        self.lose = set()
        self.calls = []
        self.gate = None
        self.blocked = False
        self.gateway = sdk.ReferenceGateway(
            "https://gateway.test", CONSUMER_PASSPORT["id"], service_key="key",
            transport=httpx.MockTransport(self.dispatch),
        )
        primary = CONSUMER_PASSPORT["dependencies"][0]
        self.bindings = sdk.ReferenceBindings(
            passport=CONSUMER_PASSPORT | {
                "dependencies": [primary, primary | {"id": "io.test.alternate", "name": "alternate"}],
                "references": {"version": 1, "uses": [USE | {"target": "item"}, USE | {"target": "item", "owner": "io.test.alternate"}]},
            },
            storage=PerCallConnection(factory=self.session, finalize=lambda store: store.close()),
            storage_type=sdk.ReferenceConsumerStorage, gateway=self.gateway, machine=self.owner.machine,
            access={"entry": TaskAccessAction}, writes={"entry": WriteTaskAction},
        )

    def session(self):
        return sdk.ReferenceConsumerStorage(connection_params=self.dsn)

    async def initialize(self):
        self.db = await asyncpg.connect(self.dsn)
        for installation in (self.owner.owner, self.owner.consumer):
            await self.db.execute(
                "INSERT INTO reference_admissions (organization_id,id,organization_plugin_id,"
                "admission_epoch,reference_admission_state,created_at) VALUES($1,$2,$3,1,'open',now())",
                self.owner.org, uuid4(), installation,
            )
        async with self.owner.transaction() as resource:
            for target in self.owner.targets:
                await resource.create_reference_target(self.owner.target(target))
        store = self.session()
        await store.open()
        try:
            await store.begin()
            await store.create_reference_source(self.owner.org, self.owner.consumer, self.source)
            for slot in (self.slot, self.second):
                await store.create_reference_slot(self.owner.org, self.source.lifetime, "attachment", slot)
            await store.commit()
        finally:
            await store.close()

    async def dispatch(self, request):
        path = request.url.path
        self.calls.append(request.url.raw_path)
        data = json.loads(request.content) if request.content else {}
        if path == "/api/v1/gateway/service-token":
            assert data == {"organization": "atlas", "service_key": "key"}
            return httpx.Response(200, json={"token": "service"})
        if path == "/api/v1/gateway/reference-provider":
            assert request.headers["authorization"] in ("Bearer person", "Bearer service")
            reply = {"organization_id": str(self.owner.org), "consumer_organization_plugin_id": str(self.owner.consumer)}
            if "provider_id" in data:
                if data["provider_id"] == "io.test.alternate" and self.alternate:
                    reply.update(owner="alternate", owner_organization_plugin_id=str(self.alternate.owner))
                else:
                    assert data["provider_id"] == USE["owner"]
                    reply.update(owner="stock", owner_organization_plugin_id=str(self.owner.owner))
            return httpx.Response(200, json=reply)
        if path == "/api/v1/presence/plugin-write":
            assert data["token"] == "person"
            return httpx.Response(403, json={"error": "following_read_only"}) if self.blocked else httpx.Response(200, json={})
        selected = self.alternate if path.startswith("/p/alternate/") else self.owner
        assert selected is not None and path.startswith(("/p/stock/api/atlas/references/v1/", "/p/alternate/api/atlas/references/v1/"))
        command = path.rsplit("/", 1)[1]
        if request.method == "GET":
            command = "open" if command == "open" else "resolve"
            query = dict(request.url.params)
            payload = sdk.ReferenceTargetRequest(type="item", **query)
        else:
            payload = (sdk.ReferenceBody if command == "reserve" else sdk.ReferenceSettlement).model_validate(data)
        assert request.headers["authorization"] == ("Bearer person" if command in ("reserve", "resolve", "open") else "Bearer service")
        if command in self.offline and (self.fail_owner is None or self.fail_owner == selected.owner):
            return httpx.Response(503)
        try:
            response = await selected.call(command, payload)
        except sdk.ReferenceRefusalError as refusal:
            return httpx.Response(refusal.status, json={"error": refusal.reason})
        if self.gate and command == "reserve":
            await self.gate()
        if command in self.lose:
            self.lose.remove(command)
            raise httpx.ReadTimeout("committed reply lost")
        answer = response.model_dump(mode="json")
        if self.forge and command == "confirm":
            answer.update(self.forge)
        return httpx.Response(200, json=answer)

    def params(self, *, kind="attach", slot=None, version=0, target=None, **changes):
        values = {"source": self.source}
        if kind != "open":
            values["operation_id"] = uuid4()
        if kind != "remove":
            values.update(relation="attachment", slot=(slot or self.slot).model_copy(update={"version": version}))
        if kind in ("attach", "replace"):
            values.update(target=target or self.target, owner=USE["owner"])
        params = {
            "attach": sdk.AttachReferenceParams, "replace": sdk.ReplaceReferenceParams,
            "detach": sdk.DetachReferenceParams, "remove": sdk.RemoveReferenceSourceParams,
            "open": sdk.OpenSavedReferenceParams,
        }[kind]
        return params(**(values | changes))

    async def run(self, params):
        action = {
            sdk.AttachReferenceParams: sdk.AttachReferenceAction, sdk.ReplaceReferenceParams: sdk.ReplaceReferenceAction,
            sdk.DetachReferenceParams: sdk.DetachReferenceAction, sdk.RemoveReferenceSourceParams: sdk.RemoveReferenceSourceAction,
            sdk.OpenSavedReferenceParams: sdk.OpenSavedReferenceAction,
        }[type(params)]
        context = Context(user=Member(user_id=str(self.owner.member), organization="atlas", roles=(MemberRole,), credential=SecretStr("person")))
        store = self.session()
        await store.open()
        try:
            return await self.owner.machine.run(context, action(), params, self.bindings.connections | {sdk.CONSUMER: store})
        finally:
            await store.close()

    async def due(self, *, restart=False, retry=False):
        if restart:
            self.bindings.recovery = sdk.ReferenceRecovery(self.owner.machine, self.bindings.storage, self.gateway)
        await self.db.execute(
            "UPDATE reference_operations SET next_retry_at=now() WHERE organization_id=$1 AND next_retry_at IS NOT NULL",
            self.owner.org,
        )
        return await self.bindings.recovery.run_once(retry=retry)

    async def current(self):
        return set(await self.db.fetch(
            "SELECT id,reference_target_id FROM reference_attachments WHERE organization_id=$1 AND reference_attachment_state='current'",
            self.owner.org,
        ))

    async def holds(self):
        return {tuple(row) for row in await self.db.fetch(
            "SELECT reference_attachment_id,reference_target_id FROM protected_references "
            "WHERE organization_id=$1 AND protected_reference_state IN ('reserved','confirmed')",
            self.owner.org,
        )}


@pytest_asyncio.fixture
async def contract(reference_database):
    instance = Contract(reference_database)
    await instance.initialize()
    try:
        yield instance
    finally:
        await instance.db.execute(
            "UPDATE reference_admissions SET reference_admission_state='held' WHERE organization_id=$1", instance.owner.org
        )
        await instance.db.close()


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
