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

from maxitor.core.errors import CoreRefusalError, SignInRefusedError
from maxitor.core.extension_api import Socket
from maxitor.core.extension_api.delivery import (
    EndPeriodParams,
    EndPeriodResult,
    PendingParams,
    PendingResult,
    SkipParams,
    SkipResult,
    TargetParams,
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
from maxitor.core.extension_api.inspect_status_params import InspectStatusParams
from maxitor.core.extension_api.inspect_status_result import InspectStatusResult
from maxitor.core.extension_api.writer_report_params import WriterReportParams
from maxitor.core.extension_api.writer_report_result import WriterReportResult
from maxitor.core.extensions.event_read_scope import approved_reads
from maxitor.core.plugins.storage.plugins_storage import PluginsStorage
from maxitor_plugin_sdk.core_target import CoreTarget, select_core
from maxitor_plugin_sdk.events.writer_settings import WriterSettings

from aoa.action_machine.intents.meta import meta
from aoa.action_machine.resources import BaseController

# The marketplace uses the controller's typed inputs and queue evidence.
# The core alone owns the socket, its dispatch table and the extension binding.
__all__ = [
    "INTAKE",
    "OPTIONAL_EVENTS_CORE_RANGE",
    "OPTIONAL_EVENTS_RANGE",
    "EventIntakeController",
    "IntakeUnavailableError",
    "PendingParams",
    "PendingResult",
    "TargetParams",
    "process_hashes",
]

INTAKE = "event_intake"
OPTIONAL_EVENTS_RANGE = ">=1.5,<2"
OPTIONAL_EVENTS_CORE_RANGE = ">=4.26,<5"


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
    def __init__(self, verifiers: Mapping[str, str], operators: frozenset[str] = frozenset()) -> None:
        self.operators = operators
        self._operations: dict[str, Callable[[Any], Awaitable[Any]]] = {}
        self.generation = ""
        self._recheck: Callable[[], None] | None = None
        self._handler: Intake | None = None
        self._inspect: Inspect | None = None
        self._reads: Socket | None = None
        self._verifiers = dict(verifiers)
        self._catalog: dict[str, Any] = {}
        self._core_version = ""
        self.ended_recovery_needed = False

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
        target: CoreTarget | None = None,
    ) -> Iterator[None]:
        if self._handler is not None:
            raise ValueError("duplicate events binding")
        release = (target or select_core(version("maxitor"))).writer
        if release is None or release.producer != "core" or release.version != version("maxitor"):
            raise ValueError("core release lacks event evidence")
        self._catalog = release.contract["catalog"]
        self._core_version = release.version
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
            self._core_version = ""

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

    async def require_writer(self, store: PluginsStorage, writer: str, release: str, process: str, tag: str) -> None:
        self.require_live()
        if writer == "core":
            digest = self.process_digest(process)
            if process != "web":
                verifier = await store.event_process_key(process)
                if not verifier or verifier.revoked_at is not None or verifier.key_hash != digest:
                    raise SignInRefusedError("unauthorized")
            if not digest or release != self._core_version or hashlib.sha256(digest.encode()).hexdigest() != tag:
                raise SignInRefusedError("unauthorized")
        else:
            source = await store.event_writer(None, release)
            if process != "plugin" or source is None or source.plugin.entity is None:
                raise SignInRefusedError("unauthorized")
            if (
                source.plugin.entity.passport_id != writer
                or not source.service_key_hash
                or hashlib.sha256(source.service_key_hash.encode()).hexdigest() != tag
            ):
                raise SignInRefusedError("unauthorized")

    async def status(self, organization: UUID | None) -> InspectStatusResult:
        return await self._call("status", InspectStatusParams(organization=organization), InspectStatusResult)

    async def report(self, request: WriterReportParams) -> WriterReportResult:
        return await self._call("report", request, WriterReportResult)

    async def ended(self, organization: UUID, subscriber: str, since: datetime, grant: UUID | None) -> None:
        try:
            await self.reconcile(
                EndPeriodParams(organization=organization, subscriber=subscriber, since=since, grant=grant)
            )
        except IntakeUnavailableError:
            self.ended_recovery_needed = True
            raise

    async def revoked(self, organization: UUID, subscriber: str, periods: tuple[UUID, ...]) -> tuple[UUID, ...]:
        """Return only the period identities acknowledged by the selected binding."""
        result = await self.reconcile(EndPeriodParams(organization=organization, subscriber=subscriber, periods=periods))
        return result.periods

    async def pending(self, params: PendingParams) -> PendingResult:
        return await self._call("pending", params, PendingResult)

    async def reconcile(self, params: EndPeriodParams) -> EndPeriodResult:
        return await self._call("reconcile", params, EndPeriodResult)

    async def skip_failed(
        self, store: PluginsStorage, *, organization: UUID, subscriber: str, actor: UUID, event_id: UUID, position: int,
        expected_period: UUID | None = None, repeat_only: bool = False,
    ) -> SkipResult:
        """Build the private request from the administrator's reviewed position."""
        target = SkipParams(
            organization=organization,
            subscriber=subscriber,
            actor=actor,
            event_id=event_id,
            position=position,
            expected_period=expected_period,
            allow_repeat=repeat_only,
            repeat_only=repeat_only,
        )
        return await self.skip(target, store)

    async def skip(self, params: SkipParams, store: PluginsStorage) -> SkipResult:
        """The caller holds the lifecycle guard and has authorized the administrator."""
        if not self._reads or not self._reads.enabled_plugins:
            raise IntakeUnavailableError("events_unavailable")
        with approved_reads(store, params.organization, "core", version("maxitor")):
            enabled = await self._reads.enabled_plugins(EnabledParams(organization=params.organization, writer="core"))
        return await self._call("skip", params.model_copy(update={"journal": enabled.journal}), SkipResult)

    def core_event(self, name: str, *, release: str | None = None) -> dict[str, Any] | None:
        """Only the selected release owns this application-local snapshot."""
        if release is not None and (not self._core_version or release != self._core_version):
            raise ValueError("core event catalog unavailable")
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
