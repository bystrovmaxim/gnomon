"""Stand-only example using the public extension interface."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from maxitor.core.extension_api import Binding, resource_action

from maxitor_probe.actions.record_observation import RecordObservationAction, RecordParams, RecordResult


@resource_action(RecordObservationAction)
@asynccontextmanager
async def bind(binding: Binding[RecordParams, RecordResult]) -> AsyncIterator[None]:
    """Read once when connected. The host owns the lifetime of the private connection."""
    if binding.resource is None:
        raise ValueError("Missing observation storage")
    socket = binding.sockets["probe-read"]
    release = await socket.read_version()
    await binding.resource(RecordParams(version=release.version))
    yield
