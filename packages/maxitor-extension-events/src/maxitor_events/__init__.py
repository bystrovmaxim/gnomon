"""Bind the approved event intake to the private queue for this application."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from maxitor.core.extension_api import Binding, resource_action
from maxitor.core.extension_api.events import IntakeParams, IntakeResult

from maxitor_events.actions.accept_events_action import AcceptEventsAction


@resource_action(AcceptEventsAction)
@asynccontextmanager
async def bind(binding: Binding[IntakeParams, IntakeResult]) -> AsyncIterator[None]:
    """The host lends this operation to the authenticated entry point for the binding lifetime."""
    if binding.resource is None or set(binding.sockets) != {"events-accept"}:
        raise ValueError("Missing private event intake")
    yield
