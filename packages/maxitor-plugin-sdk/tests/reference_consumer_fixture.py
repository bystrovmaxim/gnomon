"""A consumer with real PostgreSQL storage and controlled responses from an independent owner."""

import asyncio
import json
import secrets
from uuid import uuid4

import asyncpg
import httpx
import pytest
import pytest_asyncio
from maxitor_plugin_sdk import references as sdk
from maxitor_plugin_sdk.installation_authority import InstallationAuthority
from maxitor_plugin_sdk.plugin_schema import reference_statements
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain
from maxitor_plugin_sdk.roles import MemberRole
from pydantic import Field, SecretStr

from aoa.action_machine.context import Context, UserInfo
from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.resources.per_call_connection import PerCallConnection
from aoa.action_machine.runtime.tools_box import ToolsBox
from tests.reference_owner_fixture import Owner
from tests.test_reference_passport import CONSUMER as CONSUMER_PASSPORT
from tests.test_reference_passport import USE


class Member(UserInfo):
    organization: str
    installation: InstallationAuthority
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
        self.authority = InstallationAuthority(
            organization_id=self.owner.org, installation_id=self.owner.consumer, release=uuid4(), enabled_since=self.owner.period,
        )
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
        self.service_key = secrets.token_urlsafe(24)
        self.gateway = sdk.ReferenceGateway(
            "https://gateway.test", CONSUMER_PASSPORT["id"], service_key=self.service_key,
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
        return sdk.ReferenceConsumerStorage(connection_params={"dsn": self.dsn, "server_settings": {"application_name": str(self.authority.release)}})

    async def initialize(self):
        self.db = await asyncpg.connect(self.dsn)
        for authority in (self.owner.authority, self.authority):
            installation = authority.installation_id
            await self.db.execute(
                "INSERT INTO active_writers VALUES($1,$2,$3,'enabled',$4)",
                self.owner.org, installation, authority.release, authority.enabled_since,
            )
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
            assert data == {"organization": "atlas", "service_key": self.service_key}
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
        return await self.forward(request, data)

    async def forward(self, request, data):
        """The gateway selects the owner and checks the permitted credential for the step."""
        path = request.url.path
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
        return await self.deliver(selected, command, payload)

    async def deliver(self, selected, command, payload):
        """Separate failures before delivery from lost replies after the owner's commit."""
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
        context = Context(user=Member(user_id=str(self.owner.member), organization="atlas", roles=(MemberRole,), credential=SecretStr("person"), installation=self.authority))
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
