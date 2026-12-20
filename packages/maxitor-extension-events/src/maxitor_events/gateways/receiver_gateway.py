"""Signal request handoff separately from waiting for the bounded reply."""

import asyncio
import json
import re
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

import httpx
from maxitor.core.extension_api.delivery import TargetParams, TargetResult

from aoa.action_machine.intents.meta import meta
from aoa.action_machine.resources import BaseGateway


@dataclass(frozen=True, slots=True)
class Dispatch:
    reply: asyncio.Task[bool]
    expires: float


class _RequestBody(httpx.AsyncByteStream):
    """Signal only after the transport consumed the entire authorized body."""

    def __init__(self, payload: bytes) -> None:
        self.payload = payload
        self.handed_off = asyncio.Event()
        self.closed = False

    async def __aiter__(self) -> AsyncIterator[bytes]:
        if self.closed:
            raise asyncio.CancelledError
        yield self.payload
        self.handed_off.set()


@meta(description="Request one scoped token and deliver one immutable envelope")
class ReceiverGateway(BaseGateway):
    deadline = 30.0

    def __init__(
        self,
        resolve: Callable[[TargetParams], Awaitable[TargetResult]],
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        recheck: Callable[[], None] | None = None,
    ) -> None:
        self.resolve = resolve
        self.transport = transport
        self.recheck = recheck
        self._pending: set[asyncio.Task[bool]] = set()

    @classmethod
    def get_wrapper_class(cls) -> None:
        return None

    def current(self) -> None:
        if self.recheck:
            self.recheck()

    async def _post(self, target: TargetResult, body: _RequestBody, event_id: str) -> bool:
        if (
            not target.endpoint
            or not target.token
            or not re.fullmatch(
                r"http://127\.0\.0\.1:[0-9]{1,5}/p/[a-z][a-z0-9_]*/api/[a-z0-9-]+/[a-zA-Z0-9_/-]+", target.endpoint
            )
        ):
            return False
        headers = {
            "Authorization": "Bearer " + target.token,
            "Content-Type": "application/json",
            "Content-Length": str(len(body.payload)),
        }
        async with httpx.AsyncClient(
            transport=self.transport, trust_env=False, timeout=self.deadline, follow_redirects=False
        ) as client:
            reply = await client.post(target.endpoint, content=body, headers=headers)
        if reply.status_code != 200 or len(reply.content) > 4096:
            return False
        value = reply.json()
        return (
            isinstance(value, dict)
            and set(value) == {"id", "received"}
            and value["id"] == event_id
            and value["received"] is True
        )

    def _finished(self, task: asyncio.Task[bool]) -> None:
        self._pending.discard(task)
        if not task.cancelled():
            task.exception()

    @asynccontextmanager
    async def dispatch(self, target: TargetResult, content: str, mark: int) -> AsyncIterator[Dispatch | None]:
        """Use a single deadline for transport handoff and the following response wait."""
        loop = asyncio.get_running_loop()
        expires = loop.time() + self.deadline
        envelope: dict[str, Any] = json.loads(content)
        envelope["acknowledged_mark"] = mark
        body = _RequestBody(json.dumps(envelope, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode())
        task = asyncio.create_task(self._post(target, body, envelope["id"]))
        self._pending.add(task)
        task.add_done_callback(self._finished)
        signal = asyncio.create_task(body.handed_off.wait())
        try:
            await asyncio.wait(
                {task, signal}, timeout=max(0, expires - loop.time()), return_when=asyncio.FIRST_COMPLETED
            )
            if not body.handed_off.is_set():
                body.closed = True
                task.cancel()
                yield None
            else:
                yield Dispatch(task, expires)
        finally:
            body.closed = True
            signal.cancel()
            if not task.done() and not task.cancelling():
                task.cancel()

    async def outcome(self, call: Dispatch) -> str:
        """A timed-out task loses the right to settle even if the backend finishes later."""
        try:
            remaining = max(0, call.expires - asyncio.get_running_loop().time())
            done, _ = await asyncio.wait({call.reply}, timeout=remaining)
            if not done:
                call.reply.cancel()
                return "timeout"
            return "delivered" if call.reply.result() else "invalid_receipt"
        except httpx.TimeoutException:
            return "timeout"
        except (ValueError, httpx.HTTPError, OSError):
            return "receiver_unavailable"
