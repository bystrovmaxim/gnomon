"""The private observer exposes only its count to members and its declared inputs to the worker."""

import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import cast
from uuid import UUID

import jwt
import yaml
from maxitor_plugin_sdk.events.handled_events import RECEIPTS, ClaimEventAction, ClaimEventParams
from maxitor_plugin_sdk.events.machine import EventMachine
from maxitor_plugin_sdk.events.plugin_writer import verify_plugin
from maxitor_plugin_sdk.events.received_any_event import ReceivedAnyEvent
from maxitor_plugin_sdk.events.received_event import ReceivedEvent
from maxitor_plugin_sdk.events.received_result import ReceivedResult
from maxitor_plugin_sdk.events.receiver_access import event_receiver
from maxitor_plugin_sdk.events.receiver_auth_coordinator import ReceiverAuthCoordinator
from maxitor_plugin_sdk.events.subscription import select_input
from maxitor_plugin_sdk.events.writer_settings import WriterSettings
from maxitor_plugin_sdk.roles import CORE_ROLES, MemberRole
from pydantic import BaseModel, ConfigDict, Field, model_validator

from aoa.action_machine.auth.jwt_auth.jwt_auth_coordinator import JwtAuthCoordinator
from aoa.action_machine.context import Context, UserInfo
from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.exceptions.access_denied import AccessDenied
from aoa.action_machine.intents.access_control import FORBIDDEN_OBJECT
from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.resources.per_call_connection import PerCallConnection
from aoa.action_machine.resources.postgres import PostgresPool
from aoa.action_machine.runtime.tools_box import ToolsBox
from aoa.fastapi import FastApiAdapter

from .storage import ObservationStorage, ObserverDomain

SOURCE = Path(__file__).with_name("maxitor-plugin.yaml")
PASSPORT = yaml.safe_load(SOURCE.read_text())
RULES = PASSPORT.get("events", {}).get("receives", [])
PREFIX = "/p/optional_observer/api/{organization}"


class Added(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    item_id: str
    title: str


class Renamed(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    item_id: str
    old_title: str
    new_title: str


class Invitation(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    organization_id: str
    account_id: str
    user_id: str
    invitation_id: str
    is_admin: bool


class AddedParams(ReceivedEvent[Added], BaseParams):
    pass


class RenamedParams(ReceivedEvent[Renamed], BaseParams):
    pass


class InvitationParams(ReceivedEvent[Invitation], BaseParams):
    pass


class GroupedParams(BaseParams):
    delivery: ReceivedEvent[Added] | ReceivedEvent[Renamed]

    @model_validator(mode="before")
    @classmethod
    def flat_delivery(cls, value):
        return {"delivery": value} if isinstance(value, dict) and "delivery" not in value else value


class WildcardParams(GroupedParams):
    delivery: ReceivedEvent[Added] | ReceivedEvent[Renamed] | ReceivedAnyEvent


class Reader(UserInfo):
    organization: str


class ReaderAuthCoordinator(JwtAuthCoordinator):
    async def process(self, request_data):
        verified = await super().process(request_data)
        if not verified or not verified.user:
            return None
        # AOA has verified this bearer. Bind its organization to the gateway address.
        token = request_data.headers["authorization"].partition(" ")[2]
        claims = jwt.decode(token, options={"verify_signature": False})
        code = request_data.path_params["organization"]
        if claims.get("org") != code or claims.get("purpose") not in ("host", "original"):
            return None
        user = verified.user
        return Context(
            user=Reader(user_id=user.user_id, session_id=user.session_id, roles=user.roles, organization=code)
        )


class ReadResultParams(BaseParams):
    pass


class ReadResult(BaseResult):
    count: int = Field(description="Authorized deliveries committed by this organization")


@meta(description="Read the organization's delivery count", domain=ObserverDomain)
@check_roles(MemberRole)
@connection(ObservationStorage, key="store", description="Organization counters")
class ReadResultAction(BaseAction[ReadResultParams, ReadResult]):
    @summary_aspect("Read the latest committed count only for a current member")
    @context_requires("user.organization", "user.user_id")
    async def result_summary(
        self, params: ReadResultParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> ReadResult:
        store = cast(ObservationStorage, connections["store"])
        organization = await store.organization(str(ctx.get("user.organization")), str(ctx.get("user.user_id")))
        if not organization:
            raise AccessDenied(FORBIDDEN_OBJECT)
        record = await store.current(organization)
        return ReadResult(count=record.observed_count if record else 0)


@meta(description="Count one reviewed added delivery", domain=ObserverDomain)
@event_receiver
@connection(ObservationStorage, key="store", description="The counter and its receipts")
@depends(ClaimEventAction, mode=UseCase.include, description="Claim the original delivery in the counter transaction")
class ObserveAddedAction(BaseAction[AddedParams, ReceivedResult]):
    @summary_aspect("Check the declared receiver and commit both the effect and its receipt")
    @context_requires("user.organization_id", "user.receiver")
    async def receive_summary(
        self, params: AddedParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> ReceivedResult:
        event = params
        organization = UUID(str(ctx.get("user.organization_id")))
        selected = select_input(RULES, event.writer, event.event, event.channel, event.level)
        if selected != (ctx.get("user.receiver"), event.envelope_kind):
            raise AccessDenied(FORBIDDEN_OBJECT)
        store = cast(ObservationStorage, connections["store"])
        async with store.write_transaction():
            claim = await box.run(ClaimEventAction, ClaimEventParams(
                organization_id=organization, event=event,
            ), {RECEIPTS: store})
            if claim.apply:
                await store.increment(organization)
        return ReceivedResult(id=event.id, received=True)


@meta(description="Count one reviewed renamed delivery", domain=ObserverDomain)
@event_receiver
@connection(ObservationStorage, key="store", description="The counter and its receipts")
@depends(ClaimEventAction, mode=UseCase.include, description="Claim the original delivery in the counter transaction")
class ObserveRenamedAction(BaseAction[RenamedParams, ReceivedResult]):
    @summary_aspect("Check the declared receiver and commit both the effect and its receipt")
    @context_requires("user.organization_id", "user.receiver")
    async def receive_summary(
        self, params: RenamedParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> ReceivedResult:
        event = params
        organization = UUID(str(ctx.get("user.organization_id")))
        selected = select_input(RULES, event.writer, event.event, event.channel, event.level)
        if selected != (ctx.get("user.receiver"), event.envelope_kind):
            raise AccessDenied(FORBIDDEN_OBJECT)
        store = cast(ObservationStorage, connections["store"])
        async with store.write_transaction():
            claim = await box.run(ClaimEventAction, ClaimEventParams(
                organization_id=organization, event=event,
            ), {RECEIPTS: store})
            if claim.apply:
                await store.increment(organization)
        return ReceivedResult(id=event.id, received=True)


@meta(description="Count one reviewed added delivery", domain=ObserverDomain)
@event_receiver
@connection(ObservationStorage, key="store", description="The counter and its receipts")
@depends(ClaimEventAction, mode=UseCase.include, description="Claim the original delivery in the counter transaction")
class ObserveWriterAction(BaseAction[AddedParams, ReceivedResult]):
    @summary_aspect("Check the declared receiver and commit both the effect and its receipt")
    @context_requires("user.organization_id", "user.receiver")
    async def receive_summary(
        self, params: AddedParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> ReceivedResult:
        event = params
        organization = UUID(str(ctx.get("user.organization_id")))
        selected = select_input(RULES, event.writer, event.event, event.channel, event.level)
        if selected != (ctx.get("user.receiver"), event.envelope_kind):
            raise AccessDenied(FORBIDDEN_OBJECT)
        store = cast(ObservationStorage, connections["store"])
        async with store.write_transaction():
            claim = await box.run(ClaimEventAction, ClaimEventParams(
                organization_id=organization, event=event,
            ), {RECEIPTS: store})
            if claim.apply:
                await store.increment(organization)
        return ReceivedResult(id=event.id, received=True)


@meta(description="Count one reviewed invitation delivery", domain=ObserverDomain)
@event_receiver
@connection(ObservationStorage, key="store", description="The counter and its receipts")
@depends(ClaimEventAction, mode=UseCase.include, description="Claim the original delivery in the counter transaction")
class ObserveInvitationAction(BaseAction[InvitationParams, ReceivedResult]):
    @summary_aspect("Check the declared receiver and commit both the effect and its receipt")
    @context_requires("user.organization_id", "user.receiver")
    async def receive_summary(
        self, params: InvitationParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> ReceivedResult:
        event = params
        organization = UUID(str(ctx.get("user.organization_id")))
        selected = select_input(RULES, event.writer, event.event, event.channel, event.level)
        if selected != (ctx.get("user.receiver"), event.envelope_kind):
            raise AccessDenied(FORBIDDEN_OBJECT)
        if event.fields.organization_id != str(organization):
            raise AccessDenied(FORBIDDEN_OBJECT)
        store = cast(ObservationStorage, connections["store"])
        async with store.write_transaction():
            claim = await box.run(ClaimEventAction, ClaimEventParams(
                organization_id=organization, event=event,
            ), {RECEIPTS: store})
            if claim.apply:
                await store.increment(organization)
        return ReceivedResult(id=event.id, received=True)


@meta(description="Count one reviewed grouped delivery", domain=ObserverDomain)
@event_receiver
@connection(ObservationStorage, key="store", description="The counter and its receipts")
@depends(ClaimEventAction, mode=UseCase.include, description="Claim the original delivery in the counter transaction")
class ObserveItemsAction(BaseAction[GroupedParams, ReceivedResult]):
    @summary_aspect("Check the declared receiver and commit both the effect and its receipt")
    @context_requires("user.organization_id", "user.receiver")
    async def receive_summary(
        self, params: GroupedParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> ReceivedResult:
        event = params.delivery
        organization = UUID(str(ctx.get("user.organization_id")))
        selected = select_input(RULES, event.writer, event.event, event.channel, event.level)
        if selected != (ctx.get("user.receiver"), event.envelope_kind):
            raise AccessDenied(FORBIDDEN_OBJECT)
        store = cast(ObservationStorage, connections["store"])
        async with store.write_transaction():
            claim = await box.run(ClaimEventAction, ClaimEventParams(
                organization_id=organization, event=event,
            ), {RECEIPTS: store})
            if claim.apply:
                await store.increment(organization)
        return ReceivedResult(id=event.id, received=True)


@meta(description="Count one reviewed wildcard delivery", domain=ObserverDomain)
@event_receiver
@connection(ObservationStorage, key="store", description="The counter and its receipts")
@depends(ClaimEventAction, mode=UseCase.include, description="Claim the original delivery in the counter transaction")
class ObserveAnyAction(BaseAction[WildcardParams, ReceivedResult]):
    @summary_aspect("Check the declared receiver and commit both the effect and its receipt")
    @context_requires("user.organization_id", "user.receiver")
    async def receive_summary(
        self, params: WildcardParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> ReceivedResult:
        event = params.delivery
        organization = UUID(str(ctx.get("user.organization_id")))
        # A queued named input may still arrive after a new wildcard wins for fresh events.
        selected = {select_input([rule], event.writer, event.event, event.channel, event.level) for rule in RULES}
        if (ctx.get("user.receiver"), event.envelope_kind) not in selected:
            raise AccessDenied(FORBIDDEN_OBJECT)
        store = cast(ObservationStorage, connections["store"])
        async with store.write_transaction():
            claim = await box.run(ClaimEventAction, ClaimEventParams(
                organization_id=organization, event=event,
            ), {RECEIPTS: store})
            if claim.apply:
                await store.increment(organization)
        return ReceivedResult(id=event.id, received=True)


def create_app(dsn=None, jwks_url=None, *, machine=None):
    address = dsn or os.environ["MAXITOR_PLUGIN_DSN"]
    keys = jwks_url or os.environ["MAXITOR_CORE_JWKS_URL"]
    runtime = EventMachine(settings=WriterSettings.plugin(PASSPORT["id"], PASSPORT["version"]), machine=machine)
    pools = {}

    @asynccontextmanager
    async def lifespan(_app):
        runtime.contract = verify_plugin(adapter, PASSPORT, SOURCE, "maxitor-test-optional-observer")
        async with runtime, PostgresPool(address, min_size=1, max_size=5) as pool:
            pools["store"] = pool
            yield

    def open_storage():
        return ObservationStorage(pool=pools["store"])

    async def close_storage(store):
        await store.close()

    resources = {"store": PerCallConnection(factory=open_storage, finalize=close_storage)}
    reader = ReaderAuthCoordinator(
        jwks_url=keys,
        algorithm="EdDSA",
        audience=PASSPORT["id"],
        issuer="maxitor",
        role_registry=CORE_ROLES,
        session_id_claim="sid",
    )
    adapter = FastApiAdapter(machine=runtime.machine, auth_coordinator=reader)
    adapter.get(PREFIX + "/result", ReadResultAction, connections=resources)
    actions = {
        "/events/item-added": ObserveAddedAction,
        "/events/item-renamed": ObserveRenamedAction,
        "/events/writer-added": ObserveWriterAction,
        "/events/invitation-accepted": ObserveInvitationAction,
        "/events/items": ObserveAnyAction if any(r["events"] == "any" for r in RULES) else ObserveItemsAction,
    }
    for receiver in dict.fromkeys(rule["receiver"] for rule in RULES):
        adapter.post(
            PREFIX + receiver,
            actions[receiver],
            connections=resources,
            auth_coordinator=ReceiverAuthCoordinator.for_plugin(PASSPORT["id"], receiver, keys),
        )
    app = adapter.build(lifespan=lifespan)
    app.state.action_adapter = adapter
    return app
