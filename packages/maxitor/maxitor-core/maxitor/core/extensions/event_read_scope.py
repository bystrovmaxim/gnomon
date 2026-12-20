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
    offer: tuple[str, str, str] | None
    allowed: dict[tuple[str, str], tuple[int, ...]] = field(default_factory=dict)
    handle: object | None = field(default=None, repr=False)
    active: bool = True


current: ContextVar[ReadScope | None] = ContextVar("event_read_scope", default=None)


@contextmanager
def approved_reads(
    store: PluginsStorage, organization: UUID, writer: str, release: str, *,
    offer: tuple[str, str, str] | None = None,
) -> Iterator[None]:
    """Directory-only callers cannot read versions or choose a different offer."""
    scope = ReadScope(store, organization, writer, release, offer)
    token = current.set(scope)
    try:
        yield
    finally:
        scope.active = False
        current.reset(token)
