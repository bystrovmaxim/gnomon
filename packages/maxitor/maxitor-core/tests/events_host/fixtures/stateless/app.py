"""A worker-only subscriber with no SQL connection. One atomic local snapshot per organization."""

import fcntl
import json
import os
from pathlib import Path
from uuid import UUID

from maxitor_plugin_sdk.events.machine import EventMachine
from maxitor_plugin_sdk.events.received_any_event import ReceivedAnyEvent
from maxitor_plugin_sdk.events.received_result import ReceivedResult
from maxitor_plugin_sdk.events.receiver_access import event_receiver
from maxitor_plugin_sdk.events.receiver_auth_coordinator import ReceiverAuthCoordinator

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.domain import BaseDomain
from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox
from aoa.fastapi import FastApiAdapter

ID = "io.test.stateless"
RECEIVER = "/events/input"


class ObserverDomain(BaseDomain):
    name = "stateless"
    description = "Count deliveries without a PostgreSQL role"
    events = ()


class CountParams(ReceivedAnyEvent, BaseParams):
    pass


class Snapshot:
    def __init__(self, directory: Path, organization: UUID):
        self.path = directory / str(organization)

    def read(self):
        if not self.path.exists():
            return dict(count=0, mark=0, last=None)
        return json.loads(self.path.read_bytes())

    def record(self, row):
        with self.path.with_suffix(".lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            old = self.read()
            if row.position <= old["mark"]:
                if row.position == old["mark"] and old["last"] != str(row.id):
                    raise ValueError("Different id at completed position")
                return
            if old["mark"] + 1 < row.position and row.acknowledged_mark < row.position:
                raise ValueError("Unexplained gap")
            value = dict(count=old["count"] + 1, mark=row.position, last=str(row.id))
            temporary = self.path.with_suffix(".pending")
            with temporary.open("w") as output:
                json.dump(value, output)
                output.flush()
                os.fsync(output.fileno())
            temporary.replace(self.path)
            folder = os.open(self.path.parent, os.O_RDONLY)
            try:
                os.fsync(folder)
            finally:
                os.close(folder)


@meta(description="Save the count and position together", domain=ObserverDomain)
@event_receiver
class CountAction(BaseAction[CountParams, ReceivedResult]):
    @summary_aspect("Record the next authorized position")
    @context_requires("user.organization_id", "user.receiver")
    async def count_summary(
        self, params: CountParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView
    ) -> ReceivedResult:
        if ctx.get("user.receiver") != RECEIVER or params.writer != "io.github.bystrovmaxim.notes":
            raise ValueError("Unsubscribed source")
        snapshot = Snapshot(Path(os.environ["OBSERVER_HOME"]), UUID(ctx.get("user.organization_id")))
        snapshot.record(params)
        return ReceivedResult(id=params.id, received=True)


def create_app(jwks_url):
    auth = ReceiverAuthCoordinator.for_plugin(ID, RECEIVER, jwks_url)
    adapter = FastApiAdapter(machine=EventMachine().machine, auth_coordinator=auth)
    adapter.post("/p/stateless/api/{organization}" + RECEIVER, CountAction, auth_coordinator=auth)
    app = adapter.build()
    app.state.action_adapter = adapter
    return app
