"""Pause an installation at an operation boundary without stopping its sender."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from maxitor_plugin_sdk.events.sender import Drain, Sender


class WriterHandover:
    """Shared by event-producing endpoints, incoming delivery and background writes."""

    def __init__(self, sender: Sender) -> None:
        self.sender = sender
        self._blocked: dict[str, str] = {}
        self._active: dict[str, int] = {}
        self._drains: dict[str, Drain] = {}
        self._finished: set[str] = set()

    @asynccontextmanager
    async def operation(self, organization: str) -> AsyncIterator[None]:
        if organization in self._blocked:
            raise RuntimeError("installation paused")
        self._active[organization] = self._active.get(organization, 0) + 1
        try:
            yield
        finally:
            self._active[organization] -= 1
            if not self._active[organization]:
                del self._active[organization]

    async def pause(self, organization: str, attempt: str, timeout: float) -> Drain:
        if not attempt or attempt in self._finished or organization in self._blocked or timeout <= 0:
            raise ValueError("invalid handover")
        self._blocked[organization] = attempt
        try:
            async with asyncio.timeout(timeout):
                while self._active.get(organization):
                    await asyncio.sleep(0.005)
                proof = await self.sender.pause(organization, attempt)
                self._drains[organization] = proof
                while not await self.sender.complete(proof):
                    await asyncio.sleep(0.01)
                return proof
        except BaseException:
            interrupted = self._drains.pop(organization, None)
            if interrupted is not None:
                self.sender.resume(interrupted)
            del self._blocked[organization]
            self._finished.add(attempt)
            raise

    async def valid(self, proof: Drain) -> bool:
        return self._drains.get(proof.organization) == proof and await self.sender.complete(proof)

    def resume(self, proof: Drain) -> None:
        if self._drains.get(proof.organization) == proof:
            self.sender.resume(proof)
            self._retire(proof)

    def switched(self, proof: Drain) -> None:
        if self._drains.get(proof.organization) != proof:
            raise ValueError("stale confirmation")
        self._finished.add(proof.attempt)
        del self._drains[proof.organization]

    def _retire(self, proof: Drain) -> None:
        self._finished.add(proof.attempt)
        del self._blocked[proof.organization]
        del self._drains[proof.organization]
