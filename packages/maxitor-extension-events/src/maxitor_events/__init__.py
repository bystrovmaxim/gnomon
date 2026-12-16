"""Bind the approved intake to the private queue for this application."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from maxitor.core.extension_api import Binding, resource_action
from maxitor.core.extension_api.events import InspectParams, IntakeParams, IntakeResult

from maxitor_events.actions.accept_events_action import AcceptEventsAction
from maxitor_events.actions.inspect_events_action import InspectEventsAction
from maxitor_events.settings import validate


@resource_action(AcceptEventsAction, inspect=InspectEventsAction)
@asynccontextmanager
async def bind(binding: Binding[IntakeParams, IntakeResult]) -> AsyncIterator[None]:
    """Prepare the first two UTC partitions before the host admits requests."""
    if (
        binding.resource is None
        or binding.inspect is None
        or set(binding.sockets) != {"events-accept", "core-reads", "worker"}
    ):
        raise ValueError("Missing private event binding")
    validate(binding.settings)
    await binding.inspect(InspectParams(writer="core", release="startup", ids=()))
    yield
