"""Process-local authority for opaque tab bindings."""

from __future__ import annotations

import asyncio
import hmac
import json
import re
import secrets
import time
from collections.abc import Callable

from maxitor.core.presence.live import Channel, Page, Tab
from maxitor.core.tokens import SESSION_LIMIT

from aoa.action_machine.intents.meta import meta
from aoa.action_machine.resources import BaseController
from aoa.fastapi import ConnectionRefusalError, SocketChannelController

PRESENCE_CONNECTION_KEY = "presence"


@meta(description="Issues and verifies a separate tab binding for each signed-in organization frame")
class PresenceRegistryController(BaseController):
    """
    AI-CORE-BEGIN
    ROLE: Identify a tab within one organization, account and login.
    CONTRACT: Issue without reserving a channel. Verify only against the caller's authenticated context.
    INVARIANTS: A process restart invalidates every binding. Issuance alone retains no per-tab state.
    AI-CORE-END
    """

    def __init__(self, limit: int = 2048, clock: Callable[[], float] = time.monotonic) -> None:
        if limit < 1:
            raise ValueError("Presence requires a positive socket limit")
        self.limit = limit
        self.clock = clock
        self.channels: dict[SocketChannelController, Channel] = {}
        self.tabs: dict[str, Tab] = {}
        self.people: dict[tuple[str, str], set[str]] = {}
        self.selected: dict[tuple[str, str], str] = {}
        self.pages: dict[tuple[str, str], Page] = {}
        self.order = 0
        self.revoked: set[str] = set()
        self._key = secrets.token_bytes(32)

    @classmethod
    def get_wrapper_class(cls) -> None:
        """A nested action uses the same process-local authority."""
        return None

    def _signature(self, nonce: str, organization: str, account: str, session: str) -> str:
        message = json.dumps([nonce, organization, account, session], separators=(",", ":"))
        return hmac.digest(self._key, message.encode("utf-8"), "sha256").hex()

    def issue(self, organization: str, account: str, session: str) -> str:
        """Mint an independent tab identity without storing credentials or allocating a socket slot."""
        nonce = secrets.token_hex(16)
        return nonce + self._signature(nonce, organization, account, session)

    def matches(self, binding: str, organization: str, account: str, session: str) -> bool:
        """Verify the binding with the current trusted organization and login."""
        if session in self.revoked or re.fullmatch(r"[0-9a-f]{96}", binding) is None:
            return False
        return hmac.compare_digest(binding[32:], self._signature(binding[:32], organization, account, session))

    def admit(self, socket: SocketChannelController, org: str, account: str, session: str, lifetime: float) -> None:
        """Reserve one slot only after authentication and current membership checks."""
        if lifetime <= 0 or session in self.revoked:
            raise ConnectionRefusalError(4401, "session ended")
        if len(self.channels) >= self.limit:
            raise ConnectionRefusalError(4429, "presence at capacity")
        loop = asyncio.get_running_loop()
        expiry = loop.call_later(lifetime, self.close, socket, 4401, "session expired")
        pending = loop.call_later(8, self.close, socket, 4408, "attach timed out")
        self.channels[socket] = Channel(org, account, session, expiry, pending)
        socket.send({"type": "ready", "version": 1})

    def close(self, socket: SocketChannelController, code: int, reason: str) -> None:
        socket.close(code, reason)
        self.disconnect(socket, forget=True)

    def _page(self, tab: Tab) -> Page | None:
        return self.pages.get((tab.organization, tab.page)) if tab.page is not None else None

    def _prune(self, tab: Tab) -> None:
        page = self._page(tab)
        if tab.page is not None and page and not page.watchers and not page.people:
            del self.pages[tab.organization, tab.page]

    def _publish(self, tab: Tab, *, remove: bool = False) -> None:
        page = self._page(tab)
        if page:
            row = {"id": tab.person, "name": tab.name, "followers": 0, "away": tab.socket is None}
            page.publish(tab.person, None if remove else row)
            self._prune(tab)

    def _select(self, binding: str) -> None:
        tab = self.tabs[binding]
        key = (tab.organization, tab.account)
        old = self.selected.get(key)
        if old and old != binding:
            previous = self.tabs[old]
            if previous.page != tab.page:
                self._publish(previous, remove=True)
        self.selected[key] = binding
        self._publish(tab)

    def attach(self, socket: SocketChannelController, binding: str, person: str, name: str) -> bool:
        channel = self.channels.get(socket)
        if channel is None:
            return False
        if channel.binding or not self.matches(binding, channel.organization, channel.account, channel.session):
            self.close(socket, 4409, "invalid tab binding")
            return False
        tab = self.tabs.get(binding)
        if tab and tab.socket is None and tab.until <= self.clock():
            self.expire(binding, tab.until)
            tab = None
        key = channel.organization, channel.account
        if tab is None:
            tab = Tab(*key, channel.session, person, name)
            self.tabs[binding] = tab
            self.people.setdefault(key, set()).add(binding)
        if tab.timer:
            tab.timer.cancel()
            tab.timer = None
        if tab.socket:
            old = tab.socket
            # Move ownership directly. Its eventual close callback cannot detach the replacement.
            self.channels[old].binding = None
            old.close(4410, "tab replaced")
            self.disconnect(old)
            if page := self._page(tab):
                page.watchers.discard(old)
        channel.binding = binding
        channel.attach_timeout.cancel()
        tab.socket, tab.until, tab.name = socket, 0, name
        if page := self._page(tab):
            page.watchers.add(socket)
        selected = self.selected.get(key)
        if not selected or not self.tabs[selected].socket or selected == binding:
            self._select(binding)
        return True

    def activity_order(self) -> int:
        """Sequence explicit user input before any potentially slow page access check."""
        self.order += 1
        return self.order

    def update(self, socket: SocketChannelController, page_name: str | None, view: int, activity: int) -> None:
        channel = self.channels.get(socket)
        if not channel or not channel.binding:
            return
        tab = self.tabs[channel.binding]
        key = tab.organization, tab.account
        if page_name != tab.page:
            if page := self._page(tab):
                page.watchers.discard(socket)
                if self.selected[key] == channel.binding:
                    self._publish(tab, remove=True)
                self._prune(tab)
            tab.page = page_name
            if page_name is not None:
                self.pages.setdefault((tab.organization, page_name), Page()).watchers.add(socket)
            channel.revision = channel.partial_revision = -1
        takes_focus = activity > self.tabs[self.selected[key]].order
        tab.order = max(activity, tab.order)
        if takes_focus or self.selected[key] == channel.binding:
            self._select(channel.binding)
        if channel.view != view:
            channel.view = view
            channel.revision = channel.partial_revision = -1
        (self._page(tab) or Page()).deliver(socket, channel)

    def disconnect(self, socket: SocketChannelController, *, forget: bool = False) -> None:
        channel = self.channels.pop(socket, None)
        if not channel:
            return
        channel.expiry.cancel()
        channel.attach_timeout.cancel()
        binding = channel.binding
        if not binding:
            return
        tab = self.tabs[binding]
        if page := self._page(tab):
            page.watchers.discard(socket)
            self._prune(tab)
        tab.socket = None
        key = tab.organization, tab.account
        if self.selected[key] == binding:
            live = [other for other in self.people[key] if self.tabs[other].socket]
            if live:
                self._select(max(live, key=lambda other: self.tabs[other].order))
            else:
                self._publish(tab)
        grace = min(15, max(0, channel.expiry.when() - asyncio.get_running_loop().time()))
        tab.until = self.clock() + (0 if forget else grace)
        if forget:
            self.expire(binding, tab.until)
        else:
            tab.timer = asyncio.get_running_loop().call_later(grace, self.expire, binding, tab.until)

    def expire(self, binding: str, deadline: float) -> None:
        tab = self.tabs.get(binding)
        if not tab or tab.socket or tab.until != deadline or self.clock() < deadline:
            return
        if tab.timer:
            tab.timer.cancel()
        key = tab.organization, tab.account
        if self.selected.get(key) == binding:
            self._publish(tab, remove=True)
            del self.selected[key]
        del self.tabs[binding]
        self.people[key].discard(binding)
        if not self.people[key]:
            del self.people[key]

    def revoke_session(self, session: str) -> None:
        if session not in self.revoked:
            self.revoked.add(session)
            asyncio.get_running_loop().call_later(SESSION_LIMIT.total_seconds(), self.revoked.discard, session)
        for socket, channel in list(self.channels.items()):
            if channel.session == session:
                self.close(socket, 4401, "signed out")
        for binding, tab in list(self.tabs.items()):
            if tab.session == session and not tab.socket:
                tab.until = self.clock()
                self.expire(binding, tab.until)

    def invalidate(self, organization: str, person: str | None = None) -> None:
        """Discard old grants and queued frames. A returning member rechecks the tree and live lists."""
        for socket, channel in list(self.channels.items()):
            tab = self.tabs.get(channel.binding or "")
            if channel.organization == organization and (not person or not tab or tab.person == person):
                self.close(socket, 4411, "permissions changed")
        for binding, tab in list(self.tabs.items()):
            if tab.organization == organization and not tab.socket and (not person or tab.person == person):
                tab.until = self.clock()
                self.expire(binding, tab.until)
