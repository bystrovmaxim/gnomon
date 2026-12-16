"""A bounded call to an internal backend resolved by the active core."""

import asyncio
import json
import re
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
from maxitor.core.extension_api.delivery import TargetParams, TargetResult

from aoa.action_machine.intents.meta import meta
from aoa.action_machine.resources import BaseGateway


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

    async def _post(self, target: TargetResult, body: dict[str, Any]) -> bool:
        if (
            not target.endpoint
            or not target.token
            or not re.fullmatch(
                r"http://127\.0\.0\.1:[0-9]{1,5}/p/[a-z][a-z0-9_]*/api/[a-z0-9-]+/[a-zA-Z0-9_/-]+", target.endpoint
            )
        ):
            return False
        async with httpx.AsyncClient(
            transport=self.transport, trust_env=False, timeout=self.deadline, follow_redirects=False
        ) as client:
            reply = await client.post(target.endpoint, json=body, headers={"Authorization": "Bearer " + target.token})
        if reply.status_code != 200 or len(reply.content) > 4096:
            return False
        value = reply.json()
        return (
            isinstance(value, dict)
            and set(value) == {"id", "received"}
            and value["id"] == body["id"]
            and value["received"] is True
        )

    def _finished(self, task: asyncio.Task[bool]) -> None:
        self._pending.discard(task)
        if not task.cancelled():
            task.exception()

    async def send(self, target: TargetResult, content: str, mark: int) -> str:
        body = json.loads(content)
        body["acknowledged_mark"] = mark
        task = asyncio.create_task(self._post(target, body))
        self._pending.add(task)
        task.add_done_callback(self._finished)
        try:
            done, _ = await asyncio.wait({task}, timeout=self.deadline)
            if not done:
                return "timeout"
            return "delivered" if task.result() else "invalid_receipt"
        except httpx.TimeoutException:
            return "timeout"
        except (ValueError, httpx.HTTPError, OSError):
            return "receiver_unavailable"
        finally:
            if not task.done():
                task.cancel()
