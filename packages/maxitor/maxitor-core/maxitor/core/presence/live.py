"""Ephemeral socket generations, tabs and the public index of each page."""

from __future__ import annotations

import asyncio
from collections import deque
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from maxitor.core.presence.previews import Preview

from aoa.fastapi import SocketChannelController


@dataclass
class Channel:
    """One physical admission, including its deadline before attachment."""

    organization: str
    account: str
    session: str
    expiry: asyncio.TimerHandle
    attach_timeout: asyncio.TimerHandle
    binding: str | None = None
    view: int = 0
    card_request: int = 0
    revision: int = -1
    partial_revision: int = -1
    offset: int = 0


@dataclass(frozen=True)
class RemovalReview:
    """One private review on a live tab. Never copied into a shared view."""

    revision: int
    installation: str
    identity: str = field(repr=False)
    proof: str = field(repr=False)


@dataclass
class Tab:
    organization: str
    account: str
    session: str
    person: str
    name: str
    page: str | None = None
    query: str = ""
    removal_review: RemovalReview | None = field(default=None, repr=False)
    cards: dict[str, dict[str, Any]] = field(default_factory=dict)
    cameras: dict[str, dict[str, Any]] = field(default_factory=dict)
    shell: dict[str, Any] = field(default_factory=dict)
    previews: dict[str, Preview] = field(default_factory=dict)
    preview_parts: list[str] = field(default_factory=list)
    draft_recovery: bool = False
    handover_revision: int = 0
    handover_leader: str | None = None
    cooldown_until: float = 0
    retained: tuple[str, str] | None = None
    commands: dict[str, tuple[int, str]] = field(default_factory=dict)
    order: int = 0
    socket: SocketChannelController | None = None
    until: float = 0
    timer: asyncio.TimerHandle | None = None


    def clear_overlays(self) -> None:
        self.cards = {}
        self.shell = {}
        self.previews = {}
        self.preview_parts.clear()

    def remember(self, request_id: str, revision: int, status: str) -> None:
        if len(self.commands) >= 64:
            del self.commands[next(iter(self.commands))]
        self.commands[request_id] = revision, status


@dataclass
class Page:
    """One copy of each selected person plus bounded change history shared by every viewer."""

    watchers: set[SocketChannelController] = field(default_factory=set)
    people: dict[str, dict[str, object]] = field(default_factory=dict)
    revision: int = 0
    changes: deque[tuple[int, str]] = field(default_factory=lambda: deque(maxlen=256))

    def publish(self, person: str, row: dict[str, object] | None) -> None:
        if self.people.get(person) == row:
            return
        if row is None:
            self.people.pop(person, None)
        else:
            self.people[person] = row
        self.revision += 1
        self.changes.append((self.revision, person))
        for socket in self.watchers:
            socket.send_volatile("roster_changed", {"type": "roster_changed"})

    def deliver(self, socket: SocketChannelController, channel: Channel) -> None:
        """Each read follows a current access check. All chunks share one view and revision."""
        previous = channel.revision
        if previous == self.revision:
            return
        snapshot = previous < 0 or (self.changes and previous < self.changes[0][0] - 1)
        keys = (
            list(self.people) if snapshot else list(dict.fromkeys(key for rev, key in self.changes if rev > previous))
        )
        # A very large initial roster must not fill the adapter's ordered queue in one turn.
        # Resume only while the revision still holds. Every continuation rechecks the page grant.
        start = channel.offset if channel.partial_revision == self.revision else 0
        end = min(max(1, len(keys)), start + 1024)
        for offset in range(start, end, 32):
            part = keys[offset : offset + 32]
            socket.send(
                {
                    **({"more": True} if offset + 32 >= end and end < len(keys) else {}),
                    "type": "snapshot" if snapshot else "delta",
                    "version": 1,
                    "view": channel.view,
                    "revision": self.revision,
                    "chunk": offset // 32,
                    "complete": offset + 32 >= len(keys),
                    "people": [self.people[key] for key in part if key in self.people],
                    "removed": [key for key in part if key not in self.people],
                }
            )
        if end < len(keys):
            channel.partial_revision, channel.offset = self.revision, end
        else:
            channel.partial_revision, channel.offset = -1, 0
            channel.revision = self.revision
