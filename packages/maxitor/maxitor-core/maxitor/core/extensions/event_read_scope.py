"""Authorize only the organization and exact releases seen in the current guarded read."""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from uuid import UUID

from maxitor.core.plugins.storage.plugins_storage import PluginsStorage


@dataclass
class ReadScope:
    store: PluginsStorage = field(repr=False)
    organization: UUID
    writer: str
    release: str
    allowed: set[tuple[str, str]] = field(default_factory=set)
    active: bool = True


current: ContextVar[ReadScope | None] = ContextVar("event_read_scope", default=None)


@contextmanager
def approved_reads(store: PluginsStorage, organization: UUID, writer: str, release: str) -> Iterator[None]:
    scope = ReadScope(store, organization, writer, release)
    token = current.set(scope)
    try:
        yield
    finally:
        scope.active = False
        current.reset(token)
