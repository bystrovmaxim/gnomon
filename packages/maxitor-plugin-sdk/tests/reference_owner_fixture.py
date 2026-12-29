"""Owner transaction, target and member authorization shared by both sides of the protocol."""

import asyncio
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from uuid import uuid4

import asyncpg
import pytest
import pytest_asyncio
from maxitor_plugin_sdk.installation_authority import InstallationAuthority
from maxitor_plugin_sdk.references import (
    OWNER,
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
    ReferenceAccessParams,
    ReferenceAccessResult,
    ReferenceBody,
    ReferenceObject,
    ReferenceOwnerStorage,
    ReferenceOwnerStorageWrapper,
    ReferencePanel,
    ReferenceSettlement,
    ReferenceSlot,
    ReferenceStatusAction,
    ReferenceStatusParams,
    ReferenceTargetCoreEntity,
    ReferenceUser,
    ReleaseReferenceAction,
    ReleaseReferenceParams,
    ReserveReferenceAction,
    ReserveReferenceParams,
    ResolveReferenceTargetAction,
    ResolveReferenceTargetParams,
    VerifiedReferenceScope,
)
from maxitor_plugin_sdk.references.reference_bindings_controller import BINDINGS, ReferenceBindingsController
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain
from maxitor_plugin_sdk.roles import MemberRole, ServiceRole

from aoa.action_machine.context.context import Context
from aoa.action_machine.context.user_info import UserInfo
from aoa.action_machine.graph.node_graph_coordinator_factory import create_node_graph_coordinator
from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.action_product_machine import ActionProductMachine
from aoa.action_machine.runtime.tools_box import ToolsBox


@meta(description="Only the two published test keys are readable", domain=ReferencesDomain)
@check_roles(MemberRole)
@connection(ReferenceOwnerStorageWrapper, key=OWNER, description="Read without opening another connection")
class ExampleAccessAction(BaseAction[ReferenceAccessParams, ReferenceAccessResult]):
    @summary_aspect("Resolve the test publication under the member's current permissions")
    async def access_summary(self, params: ReferenceAccessParams, state: BaseState, box: ToolsBox, connections: Connections) -> ReferenceAccessResult:
        assert isinstance(connections[OWNER], ReferenceOwnerStorageWrapper)
        panel = ReferencePanel(path="/items/demo", query={"focus": params.target_key}) if params.purpose == "open" else None
        return ReferenceAccessResult(allowed=params.target_key in ("team/7", "team%2F7"), panel=panel)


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
        self.release, self.period = uuid4(), datetime.now(UTC)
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
        )

    @property
    def authority(self):
        return InstallationAuthority(organization_id=self.org, installation_id=self.owner, release=self.release, enabled_since=self.period)

    def session(self):
        return ReferenceOwnerStorage(connection_params={"dsn": self.url, "server_settings": {"application_name": str(self.release)}})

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
        }[purpose]
        moment = datetime.now(UTC)
        member = purpose in ("open", "resolve", "reserve", "candidates")
        scope = VerifiedReferenceScope(
            purpose=purpose, organization_id=self.org, user_id=self.member if member else None,
            owner_organization_plugin_id=self.owner, owner_release_id=self.release, owner_period=self.period,
            consumer_organization_plugin_id=None if purpose == "candidates" else consumer or self.consumer,
            consumer_release_id=None if purpose == "candidates" else uuid4(),
            consumer_period=None if purpose == "candidates" else moment, request_digest="a"*64,
        )
        ctx = Context(user=ReferenceUser(
            organization="atlas", user_id=str(self.member) if member else "plugin:test.consumer", installation=self.authority,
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
    await db.execute("INSERT INTO active_writers VALUES($1,$2,$3,'enabled',$4)", case.org, case.owner, case.release, case.period)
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
