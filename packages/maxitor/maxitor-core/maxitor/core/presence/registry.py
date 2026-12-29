"""Process-local authority for opaque tab bindings."""

from __future__ import annotations

import asyncio
import hmac
import json
import re
import secrets
import time
from collections.abc import Awaitable, Callable
from urllib.parse import parse_qs

from maxitor.core.errors import ConflictError, NotAllowedError, OrganizationNotFoundError
from maxitor.core.presence import commands
from maxitor.core.presence.index import PresenceIndex
from maxitor.core.presence.live import Channel, RemovalReview, Tab
from maxitor.core.tokens import SESSION_LIMIT

from aoa.action_machine.intents.meta import meta
from aoa.action_machine.resources import BaseController
from aoa.fastapi import ConnectionRefusalError, SocketChannelController

PRESENCE_CONNECTION_KEY = "presence"


@meta(description="Issues and verifies a separate tab binding for each signed-in organization frame")
class PresenceRegistryController(PresenceIndex, BaseController):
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
        super().__init__(clock)
        self.revoked: set[str] = set()
        self.page_access: Callable[[str, str, str, str, str], Awaitable[bool]] | None = None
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
            self.pointers.leave(binding)
            old = tab.socket
            # Move ownership directly. Its eventual close callback cannot detach the replacement.
            self.channels[old].binding = None
            old.close(4410, "tab replaced")
            self.disconnect(old)
            if page := self.page_for(tab):
                page.watchers.discard(old)
        channel.binding = binding
        channel.attach_timeout.cancel()
        tab.removal_review = None
        tab.socket, tab.until, tab.name = socket, 0, name
        if page := self.page_for(tab):
            page.watchers.add(socket)
        selected = self.selected.get(key)
        if not selected or not self.tabs[selected].socket or selected == binding:
            self.select_tab(binding)
        return True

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
        if page := self.page_for(tab):
            page.watchers.discard(socket)
            self._prune(tab)
        self.pointers.leave(binding)
        tab.socket = None
        tab.removal_review = None
        tab.clear_overlays()
        self.wake_followers(tab)
        key = tab.organization, tab.account
        if self.selected[key] == binding:
            live = [other for other in self.people[key] if self.tabs[other].socket]
            if live:
                self.select_tab(max(live, key=lambda other: self.tabs[other].order))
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
        commands.end_following(self, binding, key not in self.selected)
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

    def invalidate(self, organization: str, person: str | None = None, *, removed: bool = False) -> None:
        """Discard old grants and queued frames. A returning member rechecks the tree and live lists."""
        for socket, channel in list(self.channels.items()):
            tab = self.tabs.get(channel.binding or "")
            if channel.organization == organization and (not person or not tab or tab.person == person):
                if tab:
                    if page := self.page_for(tab):
                        page.watchers.discard(socket)
                        if self.selected.get((organization, tab.account)) == channel.binding:
                            self._publish(tab, remove=True)
                        self._prune(tab)
                    tab.page, tab.query = None, ""
                    self.wake_followers(tab)
                socket.close(4403 if removed else 4411, "permissions changed")
                self.disconnect(socket, forget=removed)
        if not removed:
            return
        for binding, tab in list(self.tabs.items()):
            if tab.organization == organization and not tab.socket and (not person or tab.person == person):
                tab.until = self.clock()
                self.expire(binding, tab.until)

    def panel_source(self, binding: str, org: str, account: str, session: str, view: int, revision: int) -> str:
        """A binding alone never identifies a mounted, authorized source."""
        if not self.matches(binding, org, account, session):
            raise OrganizationNotFoundError("not_found")
        tab = self.tabs.get(binding)
        if not tab or not tab.socket or (tab.organization, tab.account, tab.session) != (org, account, session):
            raise ConflictError("view_pending")
        channel = self.channels.get(tab.socket)
        if not channel or channel.binding != binding or channel.view != view or not tab.page:
            raise ConflictError("view_pending")
        self.require_write(org, account, session, binding, revision)
        return tab.page

    def require_request(
        self, org: str, account: str, session: str, binding: str | None, revision: int | None, write: bool
    ) -> None:
        """Bound reads and all writes must describe the current tab revision."""
        if session in self.revoked or ((write or binding) and revision is None):
            raise NotAllowedError("tab_binding_required")
        if write:
            self.require_write(org, account, session, binding or "", revision if revision is not None else -1)
        elif binding and (
            not self.matches(binding, org, account, session) or self.write_versions.get(binding, 0) != revision
        ):
            raise NotAllowedError("stale_tab_revision")

    def require_write(self, org: str, account: str, session: str, binding: str, version: int) -> None:
        if not self.matches(binding, org, account, session):
            raise NotAllowedError("tab_binding_required")
        forest = self.forests.get(org)
        link = forest.links.get(account) if forest else None
        if link and link.binding == binding:
            raise NotAllowedError("following_read_only")
        if self.write_versions.get(binding, 0) != version:
            raise NotAllowedError("stale_tab_revision")

    def removal_tab(self, org: str, account: str, session: str, binding: str, revision: int) -> Tab:
        """A removal decision requires an attached current view, including after any private inspection."""
        self.require_write(org, account, session, binding, revision)
        tab = self.tabs.get(binding)
        if not tab or not tab.socket or not tab.page or (tab.organization, tab.account, tab.session) != (org, account, session):
            raise NotAllowedError("tab_binding_required")
        query = parse_qs(tab.query.lstrip("?"), keep_blank_values=True)
        if "at" in query or "from" in query or any(mode != "one" for mode in query.get("mode", ())):
            raise NotAllowedError("historical_read_only")
        return tab

    def begin_removal_review(
        self, org: str, account: str, session: str, binding: str, revision: int, installation: str,
    ) -> str:
        """Supersede even a pending inspection in the same tab."""
        tab = self.removal_tab(org, account, session, binding, revision)
        identity = secrets.token_hex(32)
        tab.removal_review = RemovalReview(revision, installation, identity, "")
        return identity

    def finish_removal_review(
        self, org: str, account: str, session: str, binding: str, revision: int,
        installation: str, identity: str, proof: str,
    ) -> None:
        tab = self.removal_tab(org, account, session, binding, revision)
        if tab.removal_review != RemovalReview(revision, installation, identity, ""):
            raise ConflictError("stale_review")
        tab.removal_review = RemovalReview(revision, installation, identity, proof) if proof else None

    def consume_removal_review(
        self, org: str, account: str, session: str, binding: str, revision: int, installation: str, proof: str,
    ) -> str:
        """Compare and clear before yielding control to a competing confirmation."""
        tab = self.removal_tab(org, account, session, binding, revision)
        review = tab.removal_review
        if (not review or review.revision != revision or review.installation != installation or not proof
                or not hmac.compare_digest(review.proof, proof)):
            raise ConflictError("stale_review")
        tab.removal_review = None
        return review.identity

    def command(self, socket: SocketChannelController, target: str | None, revision: int, request_id: str) -> None:
        commands.command(self, socket, target, revision, request_id)

    def cooldown_ms(self, binding: str) -> int:
        return commands.cooldown_ms(self, binding)

    def take_lead(self, socket: SocketChannelController, revision: int, request_id: str) -> None:
        commands.take_lead(self, socket, revision, request_id)
