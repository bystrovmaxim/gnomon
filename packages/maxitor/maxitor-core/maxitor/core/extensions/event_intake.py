"""One serving application owns the selected events binding and its credential verifiers."""

import hashlib
import os
import re
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from importlib.metadata import version
from typing import Any

from maxitor.core.errors import CoreRefusalError
from maxitor.core.extension_api import Socket
from maxitor.core.extension_api.events import Inspect, InspectParams, InspectResult, Intake, IntakeParams, IntakeResult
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
    def connected(self, handler: Intake, inspector: Inspect | None = None, reads: Socket | None = None) -> Iterator[None]:
        if self._handler is not None:
            raise ValueError("duplicate events binding")
        release = select_core(version("maxitor")).writer
        if release is None:
            raise ValueError("core release lacks event evidence")
        self._catalog = release.contract["catalog"]
        self._handler, self._inspect, self._reads = handler, inspector, reads
        try:
            yield
        finally:
            self._handler = self._inspect = self._reads = None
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

    def core_event(self, name: str) -> dict[str, Any] | None:
        return self._catalog.get("core:" + name)

    def require_live(self) -> None:
        if self._handler is None:
            raise IntakeUnavailableError("events_unavailable")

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
