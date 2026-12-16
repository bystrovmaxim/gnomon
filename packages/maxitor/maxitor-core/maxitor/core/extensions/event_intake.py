"""One serving application owns the selected events binding and its credential verifiers."""

import hashlib
import os
import re
from collections.abc import Awaitable, Callable, Iterator, Mapping
from contextlib import contextmanager
from datetime import datetime
from importlib.metadata import version
from typing import Any
from uuid import UUID

from maxitor.core.errors import CoreRefusalError
from maxitor.core.extension_api import Socket
from maxitor.core.extension_api.delivery import (
    EndPeriodParams,
    EndPeriodResult,
    PendingParams,
    PendingResult,
    SkipParams,
    SkipResult,
)
from maxitor.core.extension_api.events import (
    EnabledParams,
    Inspect,
    InspectParams,
    InspectResult,
    Intake,
    IntakeParams,
    IntakeResult,
)
from maxitor.core.extensions.event_read_scope import approved_reads
from maxitor.core.plugins.storage.plugins_storage import PluginsStorage
from maxitor_plugin_sdk.core_target import select_core
from maxitor_plugin_sdk.events.writer_settings import WriterSettings

from aoa.action_machine.intents.meta import meta
from aoa.action_machine.resources import BaseController

INTAKE = "event_intake"


class IntakeUnavailableError(CoreRefusalError):
    status = 503


def process_hashes(writer: WriterSettings | None) -> dict[str, str]:
    """Web holds only the other processes' verifiers. Never pass a signing key to another service."""
    if writer is None:
        return {}
    values = {"web": hashlib.sha256(writer.service_key.encode()).hexdigest()}
    for name in ("installer", "runner", "worker"):
        key = f"MAXITOR_EVENTS_{name.upper()}_KEY_SHA256"
        digest = os.environ.get(key)
        if digest is not None:
            if not re.fullmatch("[0-9a-f]{64}", digest) or digest in values.values():
                raise ValueError(f"invalid or reused verifier in {key}")
            values[name] = digest
    return values


@meta(description="The one live, approved events intake of this web process")
class EventIntakeController(BaseController):
    def __init__(self, verifiers: Mapping[str, str]) -> None:
        self._operations: dict[str, Callable[[Any], Awaitable[Any]]] = {}
        self.generation = ""
        self._recheck: Callable[[], None] | None = None
        self._handler: Intake | None = None
        self._inspect: Inspect | None = None
        self._reads: Socket | None = None
        self._verifiers = dict(verifiers)
        self._catalog: dict[str, Any] = {}

    @classmethod
    def get_wrapper_class(cls) -> None:
        return None

    def __repr__(self) -> str:
        return "EventIntakeController()"

    @contextmanager
    def connected(
        self,
        handler: Intake,
        inspector: Inspect | None = None,
        reads: Socket | None = None,
        *,
        operations: Mapping[str, Callable[[Any], Awaitable[Any]]] | None = None,
        generation: str = "",
        recheck: Callable[[], None] | None = None,
    ) -> Iterator[None]:
        if self._handler is not None:
            raise ValueError("duplicate events binding")
        release = select_core(version("maxitor")).writer
        if release is None:
            raise ValueError("core release lacks event evidence")
        self._catalog = release.contract["catalog"]
        self._operations = dict(operations or {})
        self.generation, self._recheck = generation, recheck
        self._handler, self._inspect, self._reads = handler, inspector, reads
        try:
            yield
        finally:
            self._handler = self._inspect = self._reads = None
            self.generation, self._recheck = "", None
            self._operations.clear()
            self._catalog.clear()

    @property
    def reads(self) -> Socket | None:
        return self._reads

    async def inspect(self, request: InspectParams) -> InspectResult:
        self.require_live()
        inspector = self._inspect
        if inspector is None:
            return InspectResult(receipts=(), limited=False)
        try:
            result = await inspector(request)
        except Exception:
            raise IntakeUnavailableError("events_unavailable") from None
        if inspector is not self._inspect or any(item.id not in request.ids for item in result.receipts):
            raise IntakeUnavailableError("events_unavailable")
        return result

    @property
    def delivery_active(self) -> bool:
        return bool(self._operations)

    async def _call[T](self, name: str, params: Any, result: type[T]) -> T:
        self.require_live()
        operation = self._operations.get(name)
        if operation:
            try:
                reply = await operation(params)
                if operation is self._operations.get(name) and isinstance(reply, result):
                    return reply
            except Exception:
                raise IntakeUnavailableError("events_unavailable") from None
        raise IntakeUnavailableError("events_unavailable")

    async def incompatible(
        self,
        organization: UUID,
        subscriber: str,
        rules: tuple[str, ...],
        journal: bool,
        grant: UUID | None,
        since: datetime,
    ) -> dict[str, int]:
        request = PendingParams(
            organization=organization, subscriber=subscriber, rules=rules, journal=journal, grant=grant, since=since
        )
        return (await self.pending(request)).blocked

    async def ended(self, organization: UUID, subscriber: str, since: datetime, grant: UUID | None) -> None:
        await self.reconcile(
            EndPeriodParams(organization=organization, subscriber=subscriber, since=since, grant=grant)
        )

    async def pending(self, params: PendingParams) -> PendingResult:
        return await self._call("pending", params, PendingResult)

    async def reconcile(self, params: EndPeriodParams) -> EndPeriodResult:
        return await self._call("reconcile", params, EndPeriodResult)

    async def skip(self, params: SkipParams, store: PluginsStorage) -> SkipResult:
        """The caller holds the lifecycle guard and has authorized the administrator."""
        if not self._reads or not self._reads.enabled_plugins:
            raise IntakeUnavailableError("events_unavailable")
        with approved_reads(store, params.organization, "core", version("maxitor")):
            enabled = await self._reads.enabled_plugins(EnabledParams(organization=params.organization, writer="core"))
        return await self._call("skip", params.model_copy(update={"journal": enabled.journal}), SkipResult)

    def core_event(self, name: str) -> dict[str, Any] | None:
        return self._catalog.get("core:" + name)

    def require_live(self) -> None:
        if self._handler is None:
            raise IntakeUnavailableError("events_unavailable")

    def verify_generation(self, generation: str) -> None:
        self.require_live()
        if not generation or self.generation != generation or not self._recheck:
            raise IntakeUnavailableError("deployment_changed")
        try:
            self._recheck()
        except ValueError:
            raise IntakeUnavailableError("deployment_changed") from None

    def process(self, digest: str) -> str | None:
        self.require_live()
        return next((name for name, value in self._verifiers.items() if digest == value), None)

    def process_digest(self, name: str) -> str | None:
        return self._verifiers.get(name)

    async def submit(self, request: IntakeParams) -> IntakeResult:
        handler = self._handler
        if handler is None:
            raise IntakeUnavailableError("events_unavailable")
        try:
            reply = await handler(request)
        except Exception:
            # Fail closed on storage or binding errors. The SDK retries the same id.
            raise IntakeUnavailableError("events_unavailable") from None
        if self._handler is not handler or not isinstance(reply, IntakeResult) or reply.id != request.id:
            raise IntakeUnavailableError("events_unavailable")
        return reply
