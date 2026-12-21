"""A process-local index of page rosters, active tabs and their shared views."""

import asyncio
from collections.abc import Callable

from maxitor.core.presence.following import Following
from maxitor.core.presence.live import Channel, Page, Tab
from maxitor.core.presence.pointers import PointerRelay, Scope
from maxitor.core.tokens import SESSION_LIMIT

from aoa.fastapi import SocketChannelController

LeaderView = tuple[int, str | None, str | None, str, str | None]


class PresenceIndex:
    """Keep each roster, pointer room and Follow revision consistent with tab selection."""

    def __init__(self, clock: Callable[[], float]) -> None:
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

    def page_for(self, tab: Tab) -> Page | None:
        return self.pages.get((tab.organization, tab.page)) if tab.page is not None else None

    def _prune(self, tab: Tab) -> None:
        page = self.page_for(tab)
        if tab.page is not None and page and not page.watchers and not page.people:
            del self.pages[tab.organization, tab.page]

    def _publish(self, tab: Tab, *, remove: bool = False) -> None:
        page = self.page_for(tab)
        if page:
            row = {
                "id": tab.person,
                "name": tab.name,
                "followers": self.follower_count(tab),
                "away": tab.socket is None,
            }
            page.publish(tab.person, None if remove else row)
            self._prune(tab)

    def select_tab(self, binding: str) -> None:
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
            tab.removal_review = None
            self.pointers.leave(channel.binding)
            tab.cameras.clear()
            tab.shell = {}
            tab.clear_overlays()
        tab.query = query
        if page_name != tab.page:
            if page := self.page_for(tab):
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
            self.select_tab(channel.binding)
        if changed and self.selected[key] == channel.binding:
            self.wake_followers(tab)
        if channel.view != view:
            channel.view = view
            channel.revision = channel.partial_revision = -1
        (self.page_for(tab) or Page()).deliver(socket, channel)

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

    def publish_changes(self, org: str, affected: set[str]) -> None:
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

    def advance_write_version(self, binding: str) -> None:
        self.tabs[binding].removal_review = None
        self.tabs[binding].handover_revision = 0
        self.tabs[binding].handover_leader = None
        self.write_versions[binding] = self.write_versions.get(binding, 0) + 1
        version = self.write_versions[binding]

        def retire() -> None:
            if self.write_versions.get(binding) == version and binding not in self.tabs:
                self.write_versions.pop(binding, None)

        asyncio.get_running_loop().call_later(SESSION_LIMIT.total_seconds(), retire)

    def leader_view(self, binding: str) -> LeaderView:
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
