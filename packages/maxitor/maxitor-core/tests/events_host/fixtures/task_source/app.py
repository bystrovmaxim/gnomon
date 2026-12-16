"""Storage-free organization writer with no ordinary event subscriptions or offers."""

import json
import os
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
import jwt
import yaml
from maxitor_plugin_sdk.events.event_record import organization_scope
from maxitor_plugin_sdk.events.export import export_graph
from maxitor_plugin_sdk.events.intake_client import IntakeClient
from maxitor_plugin_sdk.events.machine import EventMachine
from maxitor_plugin_sdk.events.projection import project
from maxitor_plugin_sdk.events.writer_settings import WriterSettings
from maxitor_plugin_sdk.roles import CORE_ROLES, MemberRole

from aoa.action_machine.auth.jwt_auth.jwt_auth_coordinator import JwtAuthCoordinator
from aoa.action_machine.context import Context, UserInfo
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

PASSPORT = yaml.safe_load(Path(__file__).with_name("maxitor-plugin.yaml").read_text())


class TaskClosedEvent(BaseEvent):
    task_id: str


class TasksDomain(BaseDomain):
    name = "task_source"
    description = "Tasks"
    events = (TaskClosedEvent,)


class TaskMember(UserInfo):
    organization_id: str


class CloseTaskParams(BaseParams):
    task_id: str


class CloseTaskResult(BaseResult):
    closed: bool


@meta(description="Close a task and write one organization event", domain=TasksDomain)
@check_roles(MemberRole)
class CloseTaskAction(BaseAction[CloseTaskParams, CloseTaskResult]):
    @summary_aspect("Record the completed task")
    @emits(TaskClosedEvent)
    @context_requires("user.organization_id")
    async def close_summary(
        self, params: CloseTaskParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> CloseTaskResult:
        with organization_scope(str(ctx.get("user.organization_id"))):
            await box.info(Channel.business, "Closed {%var.task_id}", TaskClosedEvent(task_id=params.task_id))
        return CloseTaskResult(closed=True)


class TaskAuthCoordinator(JwtAuthCoordinator):
    """The fixture can serve the single synthetic organization bound by its host."""

    async def process(self, request_data):
        context = await super().process(request_data)
        if not context or request_data.path_params.get("organization") != "atlas":
            return None
        token = request_data.headers["authorization"].partition(" ")[2]
        if jwt.decode(token, options={"verify_signature": False}).get("org") != "atlas":
            return None
        return Context(
            user=TaskMember(
                user_id=context.user.user_id, roles=context.user.roles, organization_id=os.environ["TASK_SOURCE_ATLAS"]
            )
        )


def create_app():
    """Run the test writer with the same authenticated service registration as the stand."""
    runtime = EventMachine(contract(), WriterSettings.plugin(PASSPORT["id"], PASSPORT["version"]))
    tokens = TaskAuthCoordinator(
        jwks_url=os.environ["MAXITOR_CORE_JWKS_URL"],
        algorithm="EdDSA",
        issuer="maxitor",
        audience=PASSPORT["id"],
        role_registry=CORE_ROLES,
        session_id_claim="sid",
    )

    @asynccontextmanager
    async def lifespan(_app):
        async with runtime:
            yield

    adapter = FastApiAdapter(machine=runtime.machine, auth_coordinator=tokens)
    adapter.post("/p/task_source/api/{organization}/close", CloseTaskAction)
    app = adapter.build(lifespan=lifespan)
    app.state.action_adapter = adapter
    return app


def contract():
    graph = export_graph(EventMachine().machine.graph_coordinator, writer=PASSPORT["id"], events={}, capture=True)
    return project(graph, PASSPORT["version"])


async def close(organization):
    rows = []

    async def intake(request):
        if request.url.path.endswith("service-token"):
            return httpx.Response(200, json={"token": "fixture"})
        if request.url.path.endswith("accept"):
            rows.extend(json.loads(request.content)["records"])
            return httpx.Response(200, json={"results": [{"id": row["id"], "status": "accepted"} for row in rows]})
        return httpx.Response(200, json={})

    settings = WriterSettings("tasks", "https://core.invalid", "fixture")
    client = IntakeClient(settings.base_url, settings.service_key, transport=httpx.MockTransport(intake))
    context = Context(user=TaskMember(user_id="member", organization_id=organization, roles=(MemberRole,)))
    async with EventMachine(contract(), settings, intake=client) as runtime:
        await runtime.machine.run(context, CloseTaskAction(), CloseTaskParams(task_id="private"), {})
    (row,) = rows
    assert row["metadata_only"] and "fields" not in row
    return row
