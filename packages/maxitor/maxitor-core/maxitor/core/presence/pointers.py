"""Latest pointer positions for authorized tab subscriptions on one group view."""

from __future__ import annotations

import asyncio
import logging
import math
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from aoa.fastapi import SocketChannelController

Scope = tuple[str, str, str, str]  # organization, root binding, page, public query
TICK = 0.05
IDLE = 10
RIPPLE = 0.7
BATCH = 128


CANVAS_BACKGROUND = "canvas:background"
PANEL_VIEWPORT = "panel:viewport"


class Position(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    pane: Literal["one", "a", "b"]
    anchor: str = Field(min_length=1, max_length=200, pattern=r"^[a-zA-Z0-9_.:-]+$")
    x: float = Field(ge=-100_000_000, le=100_000_000, allow_inf_nan=False)
    y: float = Field(ge=-100_000_000, le=100_000_000, allow_inf_nan=False)

    @model_validator(mode="after")
    def validate_coordinates(self) -> Position:
        if self.anchor == PANEL_VIEWPORT:
            if not (0 <= self.x <= 100_000 and 0 <= self.y <= 100_000):
                raise ValueError("panel coordinates must be bounded CSS pixels")
        elif self.anchor != CANVAS_BACKGROUND and not (0 <= self.x <= 1 and 0 <= self.y <= 1):
            raise ValueError("record coordinates must be fractions")
        return self


@dataclass(eq=False)
class Subscription:
    socket: SocketChannelController
    binding: str
    person: str
    name: str
    scope: Scope
    view: int
    epoch: int
    sequence: int = -1
    last_position: Position | None = None
    last_report: float = -math.inf


@dataclass
class Sample:
    sender: Subscription
    sequence: int
    moved: float
    position: Position | None
    readers: set[Subscription] | None
    check_code: str | None = None
    click: bool = False

    @property
    def lifetime(self) -> float:
        return RIPPLE if self.click else IDLE


@dataclass
class Room:
    members: dict[str, Subscription] = field(default_factory=dict)
    pending: OrderedDict[tuple[str, bool], Sample] = field(default_factory=OrderedDict)
    timer: asyncio.TimerHandle | None = None
    checking: asyncio.Task[None] | None = None


class PointerRelay:
    def __init__(
        self,
        clock: Callable[[], float],
        authorize: Callable[[Sample, list[Subscription]], Awaitable[set[Subscription]]] | None = None,
    ) -> None:
        self.authorize = authorize
        self.clock = clock
        self.rooms: dict[Scope, Room] = {}
        self.tabs: dict[str, Subscription] = {}
        self.generation = 0

    def subscribe(
        self, binding: str, socket: SocketChannelController, person: str, name: str, scope: Scope, view: int
    ) -> int:
        old = self.tabs.get(binding)
        if old and old.scope == scope and old.socket is socket and old.view == view:
            return old.epoch
        self.leave(binding)
        self.generation += 1
        sub = Subscription(socket, binding, person, name, scope, view, self.generation)
        self.rooms.setdefault(scope, Room()).members[binding] = self.tabs[binding] = sub
        return sub.epoch

    def clear(self, scope: Scope) -> None:
        room = self.rooms.pop(scope, None)
        if not room:
            return
        if room.timer:
            room.timer.cancel()
        if room.checking:
            room.checking.cancel()
        for sub in room.members.values():
            del self.tabs[sub.binding]
            self.generation += 1
            sub.socket.send_volatile("pointers", {"type": "pointer_reset", "epoch": self.generation, "view": sub.view})
            sub.socket.send_volatile("follow_state", {"type": "following_changed"})

    def leave(self, binding: str) -> None:
        sub = self.tabs.get(binding)
        if sub:
            self.clear(sub.scope)

    def begin(self, binding: str, epoch: int, view: int, sequence: int) -> Subscription | None:
        sub = self.tabs.get(binding)
        if sub and sub.epoch == epoch and sub.view == view and sequence > sub.sequence:
            sub.sequence = sequence
            return sub
        return None

    def publish(self, sample: Sample) -> None:
        sub = sample.sender
        if (
            self.tabs.get(sub.binding) is not sub
            or sub.sequence != sample.sequence
            or self.clock() - sample.moved >= sample.lifetime
        ):
            return
        # A resting pointer is renewed by its live pane. Recheck the grant on
        # renewal, while coalescing redundant reports between renewals.
        if not sample.click:
            if sample.position == sub.last_position and (not sample.position or sample.moved - sub.last_report < 2):
                return
            sub.last_position = sample.position
            sub.last_report = sample.moved
        room = self.rooms[sub.scope]
        # Replacing a value preserves its FIFO position. Busy senders cannot starve the rest.
        # A move immediately after pressing must not overwrite the press.
        room.pending[sub.binding, sample.click] = sample
        if room.timer is None and room.checking is None:
            room.timer = asyncio.get_running_loop().call_later(TICK, self.drain, sub.scope)

    def drain(self, scope: Scope) -> None:
        room = self.rooms.get(scope)
        if not room:
            return
        if room.timer:
            room.timer.cancel()
            room.timer = None
        samples = [room.pending.popitem(last=False)[1] for _ in range(min(len(room.pending), BATCH))]
        if any(sample.check_code for sample in samples):
            room.checking = asyncio.create_task(self._checked(scope, room, samples))
        else:
            self._deliver(scope, room, samples)

    async def _checked(self, scope: Scope, room: Room, samples: list[Sample]) -> None:
        try:
            for sample in samples:
                if sample.check_code:
                    sample.readers = set()
                    authorize = self.authorize
                    if authorize is not None and self.tabs.get(sample.sender.binding) is sample.sender:
                        remaining = sample.lifetime - (self.clock() - sample.moved)
                        if remaining <= 0:
                            continue
                        try:
                            async with asyncio.timeout(remaining):
                                sample.readers = await authorize(sample, list(room.members.values()))
                        except TimeoutError:
                            continue
                        except Exception:
                            logging.getLogger(__name__).exception("Could not verify a pointer record grant")
        finally:
            if self.rooms.get(scope) is room:
                room.checking = None
                self._deliver(scope, room, samples)

    def _deliver(self, scope: Scope, room: Room, samples: list[Sample]) -> None:
        now = self.clock()
        rows: list[tuple[Sample, dict[str, Any]]] = []
        for sample in samples:
            if self.tabs.get(sample.sender.binding) is not sample.sender:
                continue
            newer = room.pending.get((sample.sender.binding, sample.click))
            if newer and (
                not newer.position
                or not sample.position
                or (newer.position.pane, newer.position.anchor) != (sample.position.pane, sample.position.anchor)
            ):
                continue
            ttl = math.ceil((sample.lifetime - (now - sample.moved)) * 1000)
            if ttl > 0:
                pos = sample.position
                rows.append(
                    (
                        sample,
                        {
                            "id": sample.sender.person,
                            "name": sample.sender.name,
                            "seq": sample.sequence,
                            "point": pos.model_dump() if pos else None,
                            "ttl": ttl,
                            **({"click": True} if sample.click else {}),
                        },
                    )
                )
        for viewer in room.members.values():
            batch = []
            for sample, row in rows:
                if sample.sender is viewer:
                    continue
                if (sample.readers is None and not sample.check_code) or (sample.readers and viewer in sample.readers):
                    batch.append(row)
                elif not sample.click:
                    # A move onto a private record also retires the previous visible location.
                    batch.append({"id": sample.sender.person, "seq": sample.sequence, "point": None})
            if batch:
                viewer.socket.send_volatile(
                    "pointers", {"type": "pointers", "epoch": viewer.epoch, "view": viewer.view, "clock_ms": round(now * 1000), "rows": batch}
                )
        if room.pending:
            room.timer = asyncio.get_running_loop().call_later(TICK, self.drain, scope)
