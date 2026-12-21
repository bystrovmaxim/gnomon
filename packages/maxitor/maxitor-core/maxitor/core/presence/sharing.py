"""Resolve the visible parts of the current leader's view for one authenticated viewer."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qs

from maxitor.core.plugins.plugin_tokens import PluginTokensController
from maxitor.core.plugins.storage.plugins_storage import PluginsStorage
from maxitor.core.presence.index import LeaderView, PresenceIndex
from maxitor.core.presence.live import Tab
from maxitor.core.presence.page_access import PageAccess, follow_capable, readable_page
from maxitor.core.presence.previews import readable_previews
from maxitor.core.presence.shared_anchors import readable_cards


@dataclass(frozen=True)
class Viewer:
    store: PluginsStorage
    tokens: PluginTokensController
    member: dict[str, Any]
    account: str
    session: str
    check: PageAccess | None = None

    async def readable(self, page: str, query: str) -> str | None:
        return await readable_page(self.check, self.member, self.account, self.session, page, query)

    async def destination(
        self, tab: Tab, desired: str | None, query: str
    ) -> tuple[tuple[str, str], bool]:
        if desired and await self.readable(desired, query) == desired and await follow_capable(
            self.store, self.tokens, self.member, self.account, self.session, desired
        ):
            return (desired, query), False
        retained = tab.retained
        if retained and await self.readable(*retained) == retained[0]:
            return retained, True
        return ("/", ""), True

    async def snapshot(self, index: PresenceIndex, binding: str, tab: Tab, page: str | None) -> SharedView:
        """Read grants for one observed leader revision. A restricted page has no overlays."""
        observed = index.leader_view(binding)
        _, root, desired, query, _ = observed
        destination, blocked = await self.destination(tab, desired, query) if root else (None, False)
        source = index.tabs.get(root or "")
        overlays = None
        if source and source.socket and page and not blocked and destination == (page, tab.query):
            overlays = await _overlays(self, source, page, query)
        return SharedView(observed, source, destination, blocked, overlays)


@dataclass(frozen=True)
class SharedView:
    """Keep the source identity with the permissions checked across asynchronous reads."""

    observed: LeaderView
    source: Tab | None
    destination: tuple[str, str] | None
    blocked: bool
    overlays: dict[str, Any] | None

    def current_overlays(self, index: PresenceIndex) -> dict[str, Any] | None:
        root = self.observed[1]
        if not self.source or not self.source.socket or self.source is not index.tabs.get(root or ""):
            return None
        return self.overlays

    def payload(self, overlays: dict[str, Any] | None) -> dict[str, Any]:
        """Omit the leader's camera together with controls when the view is inaccessible."""
        revision, _, _, _, leader = self.observed
        return {
            "revision": revision,
            "can_take_lead": bool(self.source and self.source.draft_recovery),
            "leader": leader,
            "leader_id": self.source.person if self.source and not self.blocked else None,
            **(overlays or {"shell": {}, "previews": {}, "cards": {}}),
            "cameras": self.source.cameras if self.source and overlays is not None else {},
            "blocked": self.blocked,
            "destination": self.destination,
        }


async def _visible_cards(
    viewer: Viewer, source: Tab, page: str, query: str, cards: dict[str, dict[str, Any]], shell: dict[str, Any]
) -> dict[str, dict[str, str]]:
    """Only return anchors readable by both people, including selections behind a tooltip."""
    fields = parse_qs(query)
    halves = fields.get("mode") == ["side_by_side"] and bool(fields.get("from"))
    panels = {
        side: dict(focus) for side, focus in shell.get("panels", {}).items()
        if (side in ("a", "b")) == halves
    }
    selections = {
        side: {"kind": "card", "anchor": focus.pop("selection")} for side, focus in panels.items()
        if focus.get("selection")
    }
    permitted: dict[str, dict[str, str]] = {}
    if cards or selections:
        sender, login = source.account, source.session
        origin = await viewer.store.organization_for(viewer.member["code"], sender)
        if origin and origin["id"] == viewer.member["id"]:

            async def visible(anchors: dict[str, dict[str, str]]) -> dict[str, dict[str, str]]:
                if not anchors:
                    return {}
                published = await readable_cards(viewer.store, viewer.tokens, origin, sender, login, page, query, anchors)
                return await readable_cards(
                    viewer.store, viewer.tokens, viewer.member, viewer.account, viewer.session, page, query, published
                )

            permitted = await visible(cards)
            # A matching hover supplies a record grant. A dialog capability does not.
            for side, card in permitted.items():
                if card["kind"] != "dialog" and selections.get(side, {}).get("anchor") == card["anchor"]:
                    panels[side]["selection"] = selections.pop(side)["anchor"]
            for side, selected in (await visible(selections)).items():
                panels[side]["selection"] = selected["anchor"]
    if "panels" in shell:
        shell["panels"] = {side: focus for side, focus in panels.items() if focus}
    return permitted


async def _overlays(viewer: Viewer, source: Tab, page: str, query: str) -> dict[str, Any]:
    """Recheck the identity of each snapshot after all asynchronous record reads."""
    cards, shell = source.cards, source.shell
    visible_shell = dict(shell)
    permitted = await _visible_cards(viewer, source, page, query, cards, visible_shell)
    previews = source.previews
    visible_previews = {}
    if previews:
        visible_previews = await readable_previews(
            viewer.store,
            viewer.tokens,
            viewer.member,
            source,
            page,
            query,
            previews,
            viewer.account,
            viewer.session,
            viewer.check,
        )
    return {
        "shell": visible_shell if source.shell is shell else {},
        "previews": visible_previews if source.previews is previews else {},
        "cards": permitted if source.cards is cards else {},
    }
