"""Process-local authority for opaque tab bindings."""

from __future__ import annotations

import asyncio
import hmac
import json
import math
import re
import secrets
import time
from collections.abc import Callable

from maxitor.core.errors import NotAllowedError
from maxitor.core.presence.following import Following
from maxitor.core.presence.live import Channel, Page, Tab
from maxitor.core.presence.pointers import PointerRelay, Scope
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
        self.pointers = PointerRelay(clock)
        self.channels: dict[SocketChannelController, Channel] = {}
        self.tabs: dict[str, Tab] = {}
        self.people: dict[tuple[str, str], set[str]] = {}
        self.selected: dict[tuple[str, str], str] = {}
        self.pages: dict[tuple[str, str], Page] = {}
        self.forests: dict[str, Following] = {}
        self.write_versions: dict[str, int] = {}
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
            row = {
                "id": tab.person,
                "name": tab.name,
                "followers": self.follower_count(tab),
                "away": tab.socket is None,
            }
            page.publish(tab.person, None if remove else row)
            self._prune(tab)

    def _select(self, binding: str) -> None:
        tab = self.tabs[binding]
        key = (tab.organization, tab.account)
        old = self.selected.get(key)
        if old and old != binding:
            if self.shares_camera(old):
                self.pointers.leave(old)
            previous = self.tabs[old]
            previous.clear_overlays()
            if previous.page != tab.page:
                self._publish(previous, remove=True)
        self.selected[key] = binding
        if old != binding:
            self.wake_followers(tab)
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
            self.pointers.leave(binding)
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

    def update(
        self, socket: SocketChannelController, page_name: str | None, view: int, activity: int, query: str = ""
    ) -> None:
        channel = self.channels.get(socket)
        if not channel or not channel.binding:
            return
        tab = self.tabs[channel.binding]
        key = tab.organization, tab.account
        changed = page_name != tab.page or query != tab.query
        if changed or channel.view != view:
            self.pointers.leave(channel.binding)
            tab.cameras.clear()
            tab.shell = {}
            tab.clear_overlays()
        tab.query = query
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
        if changed and self.selected[key] == channel.binding:
            self.wake_followers(tab)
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
        self.pointers.leave(binding)
        tab.socket = None
        tab.clear_overlays()
        self.wake_followers(tab)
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
        self.end_following(binding, key not in self.selected)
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
                    if page := self._page(tab):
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

    def follower_count(self, tab: Tab) -> int:
        forest = self.forests.get(tab.organization)
        return len(forest.incoming.get(tab.account, ())) if forest else 0

    def pointer_scope(self, binding: str) -> Scope | None:
        tab = self.tabs[binding]
        forest = self.forests.get(tab.organization)
        if not tab.socket or not tab.page or not forest:
            return None
        link = forest.links.get(tab.account)
        if link and link.binding != binding:
            return None
        root = self.selected.get((tab.organization, forest.root(tab.account)))
        if not root or (not link and (root != binding or not forest.incoming.get(tab.account))):
            return None
        leader = self.tabs[root]
        if not leader.socket or (tab.page, tab.query) != (leader.page, leader.query):
            return None
        return tab.organization, root, tab.page, tab.query

    def shares_camera(self, binding: str) -> bool:
        tab = self.tabs[binding]
        forest = self.forests.get(tab.organization)
        return bool(
            tab.page and forest and self.selected.get((tab.organization, tab.account)) == binding
            and tab.account not in forest.links and forest.incoming.get(tab.account)
        )

    def wake_followers(self, tab: Tab) -> None:
        forest = self.forests.get(tab.organization)
        if forest:
            for account in forest.descendants(tab.account):
                owner = self.tabs.get(forest.links[account].binding)
                if owner and owner.socket:
                    owner.socket.send_volatile("follow_state", {"type": "following_changed"})

    def _changed(self, org: str, affected: set[str]) -> None:
        for account in affected:
            selected = self.selected.get((org, account))
            if selected:
                self._publish(self.tabs[selected])
            for binding in self.people.get((org, account), ()):
                self.pointers.leave(binding)
                if not self.shares_camera(binding):
                    self.tabs[binding].clear_overlays()
                socket = self.tabs[binding].socket
                if socket:
                    socket.send_volatile("follow_state", {"type": "following_changed"})

    def _new_mode(self, binding: str) -> None:
        self.tabs[binding].handover_revision = 0
        self.tabs[binding].handover_leader = None
        self.write_versions[binding] = self.write_versions.get(binding, 0) + 1
        version = self.write_versions[binding]

        def retire() -> None:
            if self.write_versions.get(binding) == version and binding not in self.tabs:
                self.write_versions.pop(binding, None)

        asyncio.get_running_loop().call_later(SESSION_LIMIT.total_seconds(), retire)

    def require_write(self, org: str, account: str, session: str, binding: str, version: int) -> None:
        if not self.matches(binding, org, account, session):
            raise NotAllowedError("tab_binding_required")
        forest = self.forests.get(org)
        link = forest.links.get(account) if forest else None
        if link and link.binding == binding:
            raise NotAllowedError("following_read_only")
        if self.write_versions.get(binding, 0) != version:
            raise NotAllowedError("stale_tab_revision")

    def command(self, socket: SocketChannelController, target: str | None, revision: int, request_id: str) -> None:
        channel = self.channels.get(socket)
        if not channel or not channel.binding:
            return
        binding = channel.binding
        tab = self.tabs[binding]
        forest = self.forests.setdefault(tab.organization, Following())
        if request_id in tab.commands:
            rev, status = tab.commands[request_id]
        else:
            old = forest.links.get(tab.account)
            affected = forest.descendants(tab.account) | {tab.account}
            status = "ok"
            if revision != forest.revision:
                status = "stale"
            elif target is None:
                if old and old.binding == binding:
                    forest.unlink(tab.account)
                    self._new_mode(binding)
                    affected.add(old.target)
            else:
                page = self._page(tab)
                selected = next(
                    (
                        self.tabs[b]
                        for (org, _), b in self.selected.items()
                        if org == tab.organization and self.tabs[b].person == target
                    ),
                    None,
                )
                if not selected or not page or target not in page.people or selected.socket is None:
                    status = "unavailable"
                elif not forest.follow(tab.account, selected.account, binding):
                    status = "cycle"
                else:
                    if old:
                        affected.add(old.target)
                        if old.binding != binding:
                            self._new_mode(old.binding)
                    tab.retained = (tab.page or "/", tab.query)
                    affected.add(selected.account)
                    self._new_mode(binding)
                    if not old or old.target != selected.account:
                        selected.socket.send(
                            {"type": "follower_joined", "name": tab.name, "person": tab.person}
                        )
            rev = forest.revision
            tab.remember(request_id, rev, status)
            if status == "ok":
                self._changed(tab.organization, affected)
        socket.send({"type": "follow_result", "request_id": request_id, "revision": rev, "status": status})

    def cooldown_ms(self, binding: str) -> int:
        tab = self.tabs[binding]
        forest = self.forests.get(tab.organization)
        if not forest:
            return 0
        link = forest.links.get(tab.account)
        if link and link.binding != binding:
            return 0
        root = self.selected.get((tab.organization, forest.root(tab.account)))
        owners = self.people.get((tab.organization, self.tabs[root].account), ()) if root else ()
        until = max(tab.cooldown_until, max((self.tabs[b].cooldown_until for b in owners), default=0))
        return max(0, math.ceil((until - self.clock()) * 1000))

    def take_lead(self, socket: SocketChannelController, revision: int, request_id: str) -> None:
        channel = self.channels.get(socket)
        if not channel or not channel.binding:
            return
        binding = channel.binding
        tab = self.tabs[binding]
        forest = self.forests.get(tab.organization)
        if request_id in tab.commands:
            rev, status = tab.commands[request_id]
        else:
            rev = forest.revision if forest else 0
            link = forest.links.get(tab.account) if forest else None
            if not forest or not link or link.binding != binding:
                status = "unavailable"
            elif revision != rev:
                status = "stale"
            elif not self.tabs[self.selected[tab.organization, forest.root(tab.account)]].draft_recovery:
                status = "unavailable"
            elif self.cooldown_ms(binding):
                status = "cooldown"
            else:
                previous = forest.root(tab.account)
                previous_binding = self.selected[tab.organization, previous]
                former = self.tabs[previous_binding]
                former.retained = (former.page or "/", former.query)
                members = forest.hand_over(tab.account, previous, previous_binding)
                rev = forest.revision
                deadline = self.clock() + 3
                for member in members:
                    owner = binding if member == tab.account else forest.links[member].binding
                    self.tabs[owner].cooldown_until = deadline
                self._new_mode(previous_binding)
                former.handover_revision = rev
                former.handover_leader = tab.name
                self._new_mode(binding)
                tab.order = self.activity_order()
                self._select(binding)
                self._changed(tab.organization, members)
                status = "ok"
            tab.remember(request_id, rev, status)
        socket.send({"type": "follow_result", "request_id": request_id, "revision": rev, "status": status})

    def end_following(self, binding: str, absent: bool) -> None:
        tab = self.tabs[binding]
        forest = self.forests.get(tab.organization)
        if not forest:
            return
        link = forest.links.get(tab.account)
        affected = forest.descendants(tab.account) | {tab.account}
        # At root expiry every follower leaves following. At intermediate expiry only its incident links end.
        remove = set()
        if link and link.binding == binding:
            remove.add(tab.account)
        if absent:
            remove.update(affected if not link else forest.incoming.get(tab.account, ()))
        for account in remove:
            old = forest.unlink(account)
            if old:
                affected.add(old.target)
                self._new_mode(old.binding)
        if remove:
            self._changed(tab.organization, affected)

    def leader_view(self, binding: str) -> tuple[int, str | None, str | None, str, str | None]:
        tab = self.tabs[binding]
        forest = self.forests.get(tab.organization)
        if not forest:
            return 0, None, None, "", None
        link = forest.links.get(tab.account)
        if not link or link.binding != binding:
            return forest.revision, None, None, "", None
        root = self.selected.get((tab.organization, forest.root(tab.account)))
        leader = self.tabs.get(root or "")
        return (
            forest.revision,
            root,
            leader.page if leader else None,
            leader.query if leader else "",
            leader.name if leader else None,
        )
