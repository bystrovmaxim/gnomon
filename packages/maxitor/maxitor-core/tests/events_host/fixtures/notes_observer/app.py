"""Fixture releases of a direct Notes subscriber, with no source imports."""

from pathlib import Path

import yaml
from maxitor_plugin_sdk.events.export import export_graph
from maxitor_plugin_sdk.events.machine import EventMachine
from maxitor_plugin_sdk.events.projection import project
from maxitor_plugin_sdk.events.received_any_event import ReceivedAnyEvent
from maxitor_plugin_sdk.events.received_event import ReceivedEvent
from maxitor_plugin_sdk.events.received_result import ReceivedResult
from maxitor_plugin_sdk.events.receiver_access import event_receiver
from maxitor_plugin_sdk.events.receiver_auth_coordinator import ReceiverAuthCoordinator
from pydantic import BaseModel, ConfigDict, model_validator

from aoa.action_machine.domain import BaseDomain
from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox
from aoa.fastapi import FastApiAdapter

PREFIX = "/p/notes_observer/api/{organization}"
# Captured by the isolated observer process before its acknowledgement is returned.
observations: list[BaseParams | ReceivedAnyEvent | ReceivedEvent] = []
VERSIONS = {
    "original": "1.0.0",
    "fix": "1.0.1",
    "drop": "2.0.0",
    "older": "0.9.0",
    "mixed": "1.1.0",
    "reverse": "1.1.1",
}


class ObserverDomain(BaseDomain):
    name = "notes_observer"
    events = ()
    description = "Ordinary observer"


class Added(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    item_id: str
    title: str


class Renamed(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    item_id: str
    old_title: str
    new_title: str


class ObserveAddedParams(ReceivedEvent[Added], BaseParams):
    pass


class ObserveRenamedParams(ReceivedEvent[Renamed], BaseParams):
    pass


class ObserveMixedParams(BaseParams):
    delivery: ReceivedEvent[Renamed] | ReceivedAnyEvent

    @model_validator(mode="before")
    @classmethod
    def flat_delivery(cls, data):
        return {"delivery": data} if isinstance(data, dict) and "delivery" not in data else data


@meta(description="Confirm the added input", domain=ObserverDomain)
@event_receiver
class ObserveAddedAction(BaseAction[ObserveAddedParams, ReceivedResult]):
    @summary_aspect("Acknowledge the original id")
    async def observe_summary(
        self, params: ObserveAddedParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> ReceivedResult:
        return ReceivedResult(id=params.id, received=True)


@meta(description="Confirm the renamed input", domain=ObserverDomain)
@event_receiver
class ObserveRenamedAction(BaseAction[ObserveRenamedParams, ReceivedResult]):
    @summary_aspect("Acknowledge the original id")
    async def observe_summary(
        self, params: ObserveRenamedParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> ReceivedResult:
        observations.append(params)
        return ReceivedResult(id=params.id, received=True)


@meta(description="Confirm the mixed input", domain=ObserverDomain)
@event_receiver
class ObserveMixedAction(BaseAction[ObserveMixedParams, ReceivedResult]):
    @summary_aspect("Acknowledge the original id")
    async def observe_summary(
        self, params: ObserveMixedParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> ReceivedResult:
        observations.append(params.delivery)
        return ReceivedResult(id=params.delivery.id, received=True)


def release(variant):
    passport = yaml.safe_load(Path(__file__).with_name("maxitor-plugin.yaml").read_text())
    passport["version"] = VERSIONS[variant]
    rules = passport["events"]["receives"]
    added, renamed = rules
    if variant == "drop":
        rules.remove(renamed)
    elif variant == "older":
        rules.remove(added)
    elif variant in ("mixed", "reverse"):
        rules[:] = [renamed, {**renamed, "events": "any"}]
        if variant == "reverse":
            rules.reverse()
    return passport


def create_app(variant="original"):
    passport = release(variant)
    machine = EventMachine().machine

    def auth(path):
        return ReceiverAuthCoordinator.for_plugin(passport["id"], path, "https://core.invalid/jwks")

    adapter = FastApiAdapter(machine=machine, auth_coordinator=auth("/events/item-added"))
    actions = {
        "/events/item-added": ObserveAddedAction,
        "/events/item-renamed": ObserveMixedAction if variant in ("mixed", "reverse") else ObserveRenamedAction,
    }
    for path in dict.fromkeys(rule["receiver"] for rule in passport["events"]["receives"]):
        adapter.post(PREFIX + path, actions[path], auth_coordinator=auth(path))
    app = adapter.build()
    app.state.action_adapter = adapter
    return app


def contract(variant):
    passport = release(variant)
    adapter = create_app(variant).state.action_adapter
    graph = export_graph(
        adapter.machine.graph_coordinator,
        writer=passport["id"],
        events=passport["events"],
        adapter=adapter,
        prefix=PREFIX,
        capture=True,
    )
    return project(graph, passport["version"])
