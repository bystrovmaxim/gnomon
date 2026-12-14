"""Apply Follow commands to the live tab index and acknowledge each request once."""

import math

from maxitor.core.presence.following import Following
from maxitor.core.presence.index import PresenceIndex
from maxitor.core.presence.live import Tab

from aoa.fastapi import SocketChannelController


def _follow_target(
    index: PresenceIndex, tab: Tab, binding: str, target: str, forest: Following, affected: set[str]
) -> str:
    old = forest.links.get(tab.account)
    page = index.page_for(tab)
    selected = next(
        (
            index.tabs[key]
            for (org, _), key in index.selected.items()
            if org == tab.organization and index.tabs[key].person == target
        ),
        None,
    )
    if not selected or not page or target not in page.people or selected.socket is None:
        return "unavailable"
    if not forest.follow(tab.account, selected.account, binding):
        return "cycle"
    if old:
        affected.add(old.target)
        if old.binding != binding:
            index.advance_write_version(old.binding)
    tab.retained = (tab.page or "/", tab.query)
    affected.add(selected.account)
    index.advance_write_version(binding)
    if not old or old.target != selected.account:
        selected.socket.send({"type": "follower_joined", "name": tab.name, "person": tab.person})
    return "ok"


def command(index: PresenceIndex, socket: SocketChannelController, target: str | None, revision: int, request_id: str) -> None:
    channel = index.channels.get(socket)
    if not channel or not channel.binding:
        return
    binding = channel.binding
    tab = index.tabs[binding]
    forest = index.forests.setdefault(tab.organization, Following())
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
                index.advance_write_version(binding)
                affected.add(old.target)
        else:
            status = _follow_target(index, tab, binding, target, forest, affected)
        rev = forest.revision
        tab.remember(request_id, rev, status)
        if status == "ok":
            index.publish_changes(tab.organization, affected)
    socket.send({"type": "follow_result", "request_id": request_id, "revision": rev, "status": status})


def cooldown_ms(index: PresenceIndex, binding: str) -> int:
    tab = index.tabs[binding]
    forest = index.forests.get(tab.organization)
    if not forest:
        return 0
    link = forest.links.get(tab.account)
    if link and link.binding != binding:
        return 0
    root = index.selected.get((tab.organization, forest.root(tab.account)))
    owners = index.people.get((tab.organization, index.tabs[root].account), ()) if root else ()
    until = max(tab.cooldown_until, max((index.tabs[b].cooldown_until for b in owners), default=0))
    return max(0, math.ceil((until - index.clock()) * 1000))


def take_lead(index: PresenceIndex, socket: SocketChannelController, revision: int, request_id: str) -> None:
    channel = index.channels.get(socket)
    if not channel or not channel.binding:
        return
    binding = channel.binding
    tab = index.tabs[binding]
    forest = index.forests.get(tab.organization)
    if request_id in tab.commands:
        rev, status = tab.commands[request_id]
    else:
        rev = forest.revision if forest else 0
        link = forest.links.get(tab.account) if forest else None
        if not forest or not link or link.binding != binding:
            status = "unavailable"
        elif revision != rev:
            status = "stale"
        elif not index.tabs[index.selected[tab.organization, forest.root(tab.account)]].draft_recovery:
            status = "unavailable"
        elif cooldown_ms(index, binding):
            status = "cooldown"
        else:
            previous = forest.root(tab.account)
            previous_binding = index.selected[tab.organization, previous]
            former = index.tabs[previous_binding]
            former.retained = (former.page or "/", former.query)
            members = forest.hand_over(tab.account, previous, previous_binding)
            rev = forest.revision
            deadline = index.clock() + 3
            for member in members:
                owner = binding if member == tab.account else forest.links[member].binding
                index.tabs[owner].cooldown_until = deadline
            index.advance_write_version(previous_binding)
            former.handover_revision = rev
            former.handover_leader = tab.name
            index.advance_write_version(binding)
            tab.order = index.activity_order()
            index.select_tab(binding)
            index.publish_changes(tab.organization, members)
            status = "ok"
        tab.remember(request_id, rev, status)
    socket.send({"type": "follow_result", "request_id": request_id, "revision": rev, "status": status})


def end_following(index: PresenceIndex, binding: str, absent: bool) -> None:
    tab = index.tabs[binding]
    forest = index.forests.get(tab.organization)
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
            index.advance_write_version(old.binding)
    if remove:
        index.publish_changes(tab.organization, affected)
