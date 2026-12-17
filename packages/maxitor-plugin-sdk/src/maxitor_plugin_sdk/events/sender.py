"""Submit to the core and retry uncertain outcomes while this process is alive."""

import asyncio
from collections import deque
from dataclasses import dataclass
from datetime import UTC, datetime
from itertools import islice
from uuid import uuid4

import httpx

from maxitor_plugin_sdk.events.intake_client import IntakeClient
from maxitor_plugin_sdk.events.projection import Document, canonical
from maxitor_plugin_sdk.events.writer_health import WriterHealth

_REASONS = frozenset({
    "unknown_organization", "writer_disabled", "undeclared_event", "invalid_payload", "invalid_record",
    "invalid_organization", "invalid_fields", "invalid_pair", "invalid_timestamp", "invalid_event", "identity_conflict",
})


@dataclass(frozen=True)
class Drain:
    """A switch must present all four coordinates to the same live sender."""

    generation: str
    owner: str
    organization: str
    attempt: str


def _prefix(records: list[Document], body: object, health: WriterHealth) -> int:
    results = body.get("results") if isinstance(body, dict) else None
    if not isinstance(results, list) or len(results) > len(records):
        return 0
    count = 0
    for row, result in zip(records, results, strict=False):
        if not isinstance(result, dict) or result.get("id") != row["id"]:
            break
        if result == {"id": row["id"], "status": "accepted"}:
            count += 1
            continue
        reason = result.get("reason")
        if (set(result) != {"id", "status", "reason"} or result["status"] != "refused"
                or not isinstance(reason, str) or reason not in _REASONS):
            break
        health.alarm("refused", row["id"], reason)
        count += 1
    return count


@dataclass(frozen=True)
class _Pending:
    record: Document
    size: int
    done: asyncio.Future[None]
    queued_at: datetime


class Sender:
    """Only the shared PostgreSQL queue is durable. Bound the in-flight retry buffer by count and bytes."""

    def __init__(
        self, owner: str, client: IntakeClient, *, limit: int = 100, wait_seconds: float = 1.0,
        capacity: int = 1024, max_bytes: int = 8 * 1024 * 1024,
    ) -> None:
        self.owner = owner
        self.generation = uuid4().hex
        self.client = client
        self.health = WriterHealth()
        self.limit = limit
        self._capacity = capacity
        self._budget = max_bytes
        self._bytes = 0
        self._wait = wait_seconds
        self._delay = 0.25
        self._pending: deque[_Pending] = deque()
        self._paused: dict[str, Drain] = {}
        self._ready = asyncio.Event()
        self.idle = asyncio.Event()
        self.idle.set()
        self._closed = False
        self._unconfirmed: set[str] = set()
        self._lost_scope = False

    @property
    def pending(self) -> int:
        return len(self._pending)

    def submit(self, row: Document) -> asyncio.Future[None]:
        organization = row["organization_id"]
        if self._closed or organization in self._paused:
            raise ValueError("writer closed or installation paused")
        size = len(canonical(row))
        if size > 1024 * 1024 or self.pending >= self._capacity or self._bytes + size > self._budget:
            self.health.alarm("overloaded", row["id"])
            if len(self._unconfirmed) < self._capacity:
                self._unconfirmed.add(organization)
            elif organization not in self._unconfirmed:
                self._lost_scope = True
            raise BufferError("writer capacity exceeded")
        ticket = asyncio.get_running_loop().create_future()
        self._pending.append(_Pending(row, size, ticket, datetime.now(UTC)))
        self._bytes += size
        self.idle.clear()
        self._ready.set()
        return ticket

    async def append(self, row: Document) -> None:
        """Wait briefly for the database receipt. An expired wait leaves the original submission pending."""
        ticket = self.submit(row)
        try:
            async with asyncio.timeout(self._wait):
                await asyncio.shield(ticket)
        except TimeoutError:
            self.health.alarm("confirmation_timeout", row["id"])

    async def pause(self, organization: str, attempt: str) -> Drain:
        if self._closed or not attempt or organization in self._paused:
            raise ValueError("invalid or concurrent drain")
        check = Drain(self.generation, self.owner, organization, attempt)
        self._paused[organization] = check
        return check

    async def complete(self, check: Drain) -> bool:
        return (
            not self._closed and self._paused.get(check.organization) == check
            and not self._lost_scope and check.organization not in self._unconfirmed
            and all(item.record["organization_id"] != check.organization for item in self._pending)
        )

    def resume(self, check: Drain) -> None:
        if self._paused.get(check.organization) == check:
            del self._paused[check.organization]

    def _retry(self, code: str) -> float:
        self.health.alarm(code)
        self._delay = min(30.0, self._delay * 2)
        return self._delay

    def _confirm(self, count: int) -> None:
        for _ in range(count):
            item = self._pending.popleft()
            self._bytes -= item.size
            if not item.done.done():
                item.done.set_result(None)
        if count and self.health.last_code and self.health.reported == self.health.revision:
            self.health.last_code = None
            self.health.changed.set()
        if not self._pending:
            self._ready.clear()
            self.idle.set()

    async def step(self) -> float:
        """Only the single background task posts batches and releases matching waiters."""
        records = [item.record for item in islice(self._pending, self.limit)]
        if not records:
            return 0.0
        try:
            reply = await self.client.submit(records)
            if reply.status_code == 429:
                self.limit = max(1, self.limit // 2)
                delay = reply.headers.get("Retry-After", "")
                seconds = int(delay) if delay.isdecimal() and len(delay) <= 5 else 0
                return max(self._retry("limit"), min(3600, seconds))
            if reply.status_code != 200:
                return self._retry("request_failed")
            confirmed = _prefix(records, reply.json(), self.health)
        except (ValueError, OSError, httpx.HTTPError, RecursionError):
            return self._retry("submission_failed")
        self._confirm(confirmed)
        if confirmed != len(records):
            return self._retry("incomplete_reply")
        self._delay = 0.25
        return 0.0

    async def report(self) -> None:
        """Keep an unsent alarm until the core confirms the sample, even if delivery recovers first."""
        counts = self.health.counts
        limits = counts["limit"] + counts["overloaded"]
        revision = self.health.revision
        sample = {
            "pending_bytes": self._bytes,
            "oldest_pending_at": self._pending[0].queued_at.isoformat() if self._pending else None,
            "failures": sum(counts.values()) - limits - counts["refused"],
            "limit_refusals": limits,
            "refusals": counts["refused"],
            "error": self.health.last_code,
        }
        try:
            response = await self.client.health(sample)
            if (
                response.status_code == 200
                and response.json() == {"recorded": True}
                and self.health.revision == revision
            ):
                self.health.reported = revision
                if not self._pending:
                    self.health.last_code = None
        except (ValueError, OSError, httpx.HTTPError):
            return

    async def reporting(self) -> None:
        """Report even with no successful submissions. Coalesce bursts of identical failures."""
        self.health.changed.set()
        while True:
            try:
                await asyncio.wait_for(self.health.changed.wait(), timeout=14)
            except TimeoutError:
                pass
            self.health.changed.clear()
            await self.report()
            await asyncio.sleep(1)

    async def run(self) -> None:
        while True:
            await self._ready.wait()
            delay = await self.step()
            if delay:
                await asyncio.sleep(delay)

    async def close(self) -> None:
        """Finish an in-flight submission during orderly shutdown. Never invent a durable receipt."""
        self._closed = True
        if not self._pending:
            return
        try:
            await asyncio.wait_for(self.idle.wait(), timeout=self._wait)
        except TimeoutError:
            self.health.alarm("unconfirmed_on_stop", self._pending[0].record["id"])
            for item in self._pending:
                item.done.cancel()
