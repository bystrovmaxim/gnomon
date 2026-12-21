"""Resolve record grants when a coalesced batch is dispatched."""

from maxitor.core.plugins.plugin_tokens import PluginTokensController
from maxitor.core.plugins.storage.plugins_storage import PluginsStorage
from maxitor.core.presence.page_access import readable_page
from maxitor.core.presence.pointers import CANVAS_BACKGROUND, PANEL_VIEWPORT, Sample, Subscription
from maxitor.core.presence.registry import PresenceRegistryController
from maxitor.core.presence.shared_anchors import readable_cards


async def pointer_readers(
    registry: PresenceRegistryController,
    store: PluginsStorage,
    tokens: PluginTokensController,
    sample: Sample,
    members: list[Subscription],
) -> set[Subscription]:
    sender = sample.sender
    org, _, page, query = sender.scope
    point, code = sample.position, sample.check_code
    if not point or not code:
        return set()
    anchor: dict[str, dict[str, str]] = {point.pane: {"anchor": point.anchor, "kind": "tooltip"}}

    async def can_read(sub: Subscription) -> bool:
        tab = registry.tabs.get(sub.binding)
        if not tab or registry.pointers.tabs.get(sub.binding) is not sub:
            return False
        member = await store.organization_for(code, tab.account)
        if point.anchor in (CANVAS_BACKGROUND, PANEL_VIEWPORT):
            return bool(
                member
                and member["id"] == org
                and await readable_page(registry.page_access, member, tab.account, tab.session, page, query) == page
            )
        return bool(
            member
            and member["id"] == org
            and await readable_cards(store, tokens, member, tab.account, tab.session, page, query, anchor)
        )

    if not await can_read(sender):
        return set()
    if page.startswith("/core/settings/"):
        # Subscription requires the same current administrator grant and historical view.
        return set(members)
    readers = set()
    for viewer in members:
        if viewer is not sender and await can_read(viewer):
            readers.add(viewer)
    return readers
