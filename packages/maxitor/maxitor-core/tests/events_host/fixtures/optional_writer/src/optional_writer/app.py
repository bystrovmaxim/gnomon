"""A test-only writer with no public mutation route. The stand supplies a service context."""

import os
from contextlib import asynccontextmanager
from pathlib import Path

import yaml
from maxitor_plugin_sdk.events.event_record import organization_scope
from maxitor_plugin_sdk.events.machine import EventMachine
from maxitor_plugin_sdk.events.plugin_writer import verify_plugin
from maxitor_plugin_sdk.events.writer_settings import WriterSettings
from maxitor_plugin_sdk.roles import CORE_ROLES, ServiceRole

from aoa.action_machine.auth.jwt_auth.jwt_auth_coordinator import JwtAuthCoordinator
from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.domain import BaseDomain
from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.emits import emits
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.logging import Channel
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.model.base_event import BaseEvent
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox
from aoa.fastapi import FastApiAdapter

SOURCE = Path(__file__).with_name("maxitor-plugin.yaml")
PASSPORT = yaml.safe_load(SOURCE.read_text())
PREFIX = "/p/optional_writer/api/{organization}"


class ItemAddedEvent(BaseEvent):
    item_id: str
    title: str


class ItemRenamedEvent(BaseEvent):
    item_id: str
    old_title: str
    new_title: str


class WriterDomain(BaseDomain):
    name = "optional_writer"
    description = "Public offers of a reviewed independent writer"
    events = (ItemAddedEvent, ItemRenamedEvent)


class WriteParams(BaseParams):
    item_id: str
    title: str
    previous: str | None = None


class WriteResult(BaseResult):
    event: str


@meta(description="Record one independently produced item event", domain=WriterDomain)
@check_roles(ServiceRole)
class WriteAction(BaseAction[WriteParams, WriteResult]):
    @summary_aspect("Offer a real typed event to the process sender in its verified organization")
    @emits(ItemAddedEvent, ItemRenamedEvent)
    @context_requires("user.organization_id")
    async def write_summary(
        self, params: WriteParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> WriteResult:
        with organization_scope(str(ctx.get("user.organization_id"))):
            if params.previous is None:
                event = ItemAddedEvent(item_id=params.item_id, title=params.title)
            else:
                event = ItemRenamedEvent(item_id=params.item_id, old_title=params.previous, new_title=params.title)
            await box.info(Channel.business, "Recorded {%var.item_id}", event)
        return WriteResult(event=type(event).__name__)


def create_app(dsn=None, jwks_url=None, *, machine=None):
    runtime = EventMachine(settings=WriterSettings.plugin(PASSPORT["id"], PASSPORT["version"]), machine=machine)
    tokens = JwtAuthCoordinator(
        jwks_url=jwks_url or os.environ["MAXITOR_CORE_JWKS_URL"],
        algorithm="EdDSA",
        issuer="maxitor",
        audience=PASSPORT["id"],
        role_registry=CORE_ROLES,
        session_id_claim="sid",
    )

    @asynccontextmanager
    async def lifespan(_app):
        runtime.contract = verify_plugin(adapter, PASSPORT, SOURCE, "maxitor-test-optional-writer")
        async with runtime:
            yield

    adapter = FastApiAdapter(machine=runtime.machine, auth_coordinator=tokens)
    app = adapter.build(lifespan=lifespan)
    app.state.action_adapter = adapter
    return app
