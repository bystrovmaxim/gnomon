"""Publish the authorized page and read its roster changes."""

from typing import Annotated, Any, Literal, cast
from urllib.parse import parse_qs, unquote_plus

from maxitor.core.actions.account import EmptyResult
from maxitor.core.actions.organizations import OpenParams
from maxitor.core.domains import OrganizationDomain
from maxitor.core.plugins.plugin_tokens import PLUGIN_TOKENS_CONNECTION_KEY, PluginTokensController
from maxitor.core.plugins.storage.plugins_storage import PLUGINS_CONNECTION_KEY, PluginsStorage
from maxitor.core.presence.page_access import follow_capable, readable_page
from maxitor.core.presence.previews import readable_previews
from maxitor.core.presence.registry import PRESENCE_CONNECTION_KEY, PresenceRegistryController
from maxitor.core.presence.shared_anchors import CardAnchor, Pane, readable_cards
from maxitor.core.roles import AccountRole
from pydantic import BaseModel, ConfigDict, Field

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.context.ctx_constants import Ctx
from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox
from aoa.fastapi import SocketChannelController


class CameraViewport(BaseModel):
    width: float = Field(gt=0, le=100_000)
    height: float = Field(gt=0, le=100_000)


class CameraPoint(BaseModel):
    x: float = Field(ge=-100_000_000, le=100_000_000, allow_inf_nan=False)
    y: float = Field(ge=-100_000_000, le=100_000_000, allow_inf_nan=False)


class CameraFrame(CameraPoint):
    """The scene centre, exact CSS translation when available and absolute magnification."""

    zoom: float = Field(ge=0.1, le=4)
    origin: CameraPoint | None = None
    viewport: CameraViewport | None = None


class ScaleWindow(BaseModel):
    start: float = Field(alias="from", ge=0, le=1e14)
    to: float = Field(ge=0, le=1e14)


class ScaleHover(BaseModel):
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=10000)


class HistoryPreview(BaseModel):
    legend: bool
    hide_small: bool = Field(alias="hideSmall")
    view: ScaleWindow | None = None
    hover: ScaleHover | None = None


class TreeView(BaseModel):
    """Opaque expansion keys only. The viewer resolves them against their own tree."""

    model_config = ConfigDict(extra="forbid", strict=True)
    branches: list[Annotated[str, Field(pattern=r"^[a-f0-9]{24}$")]] = Field(max_length=128)
    collapsed: bool


class PanelFocus(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    selection: str | None = Field(default=None, min_length=1, max_length=200, pattern=r"^[a-zA-Z0-9_.:-]+$")
    legend: bool | None = None


class ShellView(BaseModel):
    tree: TreeView | None = None
    panels: dict[Pane, PanelFocus] | None = None
    menu: Literal["people", "person", "me", "orgs", "invite", "methods"] | None = None
    person: str | None = Field(default=None, max_length=128)
    history: bool = False
    scale: HistoryPreview | None = None


class ReadPresenceParams(OpenParams):
    page: str = Field(min_length=1, max_length=1024, pattern=r"^/[^?#]*$")
    view: int = Field(ge=0)
    active: bool = False
    query: str = Field(default="", max_length=2048, pattern=r"^[^#\r\n]*$")
    pointers: bool = False
    collaboration: bool = False
    draft_recovery: bool = False
    shell: ShellView | None = None
    cards: dict[Pane, CardAnchor] | None = None
    cameras: dict[Literal["one", "a", "b"], CameraFrame] | None = None


@meta(description="Publish the authorized page and read its roster changes", domain=OrganizationDomain)
@check_roles(AccountRole)
@connection(SocketChannelController, key="socket", description="The admitted physical channel")
@connection(PresenceRegistryController, key=PRESENCE_CONNECTION_KEY, description="Process-local presence")
@connection(PluginsStorage, key=PLUGINS_CONNECTION_KEY, description="Enabled navigation tree")
@connection(PluginTokensController, key=PLUGIN_TOKENS_CONNECTION_KEY, description="Current plugin list authorization")
class ReadPresenceAction(BaseAction[ReadPresenceParams, EmptyResult]):
    """Publish the authorized page and read its roster changes."""

    @summary_aspect("Publish the authorized page and read its roster changes")
    @context_requires(Ctx.User.user_id, Ctx.User.session_id)
    async def presence_summary(
        self,
        params: ReadPresenceParams,
        state: BaseState,
        box: ToolsBox,
        connections: Connections,
        ctx: ContextView,
    ) -> EmptyResult:
        socket = cast(SocketChannelController, connections["socket"])
        registry = cast(PresenceRegistryController, connections[PRESENCE_CONNECTION_KEY])
        account, session = str(ctx.get(Ctx.User.user_id)), str(ctx.get(Ctx.User.session_id))
        activity = registry.activity_order() if params.active else 0
        channel = registry.channels.get(socket)
        if not channel or not channel.binding:
            registry.close(socket, 4409, "tab binding required")
            return EmptyResult()
        channel.card_request += 1
        card_request = channel.card_request
        store = cast(PluginsStorage, connections[PLUGINS_CONNECTION_KEY])
        member = await store.organization_for(params.code, account)
        if member is None or member["id"] != channel.organization or await store.account(account) is None:
            registry.close(socket, 4403, "membership ended")
            return EmptyResult()
        page = await readable_page(
            store,
            cast(PluginTokensController, connections[PLUGIN_TOKENS_CONNECTION_KEY]),
            member,
            account,
            session,
            params.page,
        )
        # Editor links and sign-in dialogs belong to the local person. Share navigation filters and time.
        public_fields = []
        for field in params.query.split("&"):
            key = unquote_plus(field.partition("=")[0])
            if key not in {"edit", "methods"} and not key.startswith("_"):
                public_fields.append(field)
        query = "&".join(public_fields)
        if registry.channels.get(socket) is not channel or params.view < channel.view:
            return EmptyResult()
        registry.update(socket, page, params.view, activity, query)
        if params.collaboration and channel.binding in registry.tabs:
            binding = channel.binding
            tab = registry.tabs[binding]
            if card_request == channel.card_request and tab.draft_recovery != params.draft_recovery:
                tab.draft_recovery = params.draft_recovery
                registry.wake_followers(tab)
            sharing = registry.shares_camera(binding)
            if sharing and card_request == channel.card_request and params.shell is not None:
                shell = params.shell.model_dump(exclude_none=True, by_alias=True)
                roster = registry.pages.get((tab.organization, page)) if page else None
                if shell.get("menu") != "person" or not roster or shell.get("person") not in roster.people:
                    shell.pop("person", None)
                if shell != tab.shell:
                    tab.shell = shell
                    registry.wake_followers(tab)
            if sharing and params.cameras is not None:
                frames: dict[str, dict[str, Any]] = {
                    side: frame.model_dump(exclude_none=True) for side, frame in params.cameras.items()
                }
                if frames != tab.cameras:
                    tab.cameras = frames
                    registry.wake_followers(tab)
            if sharing and card_request == channel.card_request and params.cards is not None:
                proposed: dict[str, dict[str, Any]] = {
                    side: card.model_dump(by_alias=True, exclude_none=True) for side, card in params.cards.items()
                }
                if proposed != tab.cards:
                    tab.cards = proposed
                    registry.wake_followers(tab)
            observed = registry.leader_view(binding)
            revision, root, desired, query, leader = observed
            destination = None
            blocked = False
            if root:
                tokens = cast(PluginTokensController, connections[PLUGIN_TOKENS_CONNECTION_KEY])
                if (
                    desired
                    and await readable_page(store, tokens, member, account, session, desired) == desired
                    and await follow_capable(store, tokens, member, account, session, desired)
                ):
                    destination = (desired, query)
                else:
                    blocked = True
                    retained = tab.retained
                    if (
                        retained
                        and await readable_page(store, tokens, member, account, session, retained[0]) == retained[0]
                    ):
                        destination = retained
                    else:
                        destination = ("/", "")
            source = registry.tabs.get(root or "")
            cards = source.cards if source else {}
            shell_snapshot = source.shell if source else {}
            fields = parse_qs(query)
            halves = fields.get("mode") == ["side_by_side"] and bool(fields.get("from"))
            panels = {
                side: dict(focus) for side, focus in shell_snapshot.get("panels", {}).items()
                if (side in ("a", "b")) == halves
            }
            # A selected identity needs the same two record grants as a card.
            # It can remain selected while another record has a tooltip.
            selections = {
                side: {"kind": "card", "anchor": focus.pop("selection")} for side, focus in panels.items()
                if focus.get("selection")
            }
            permitted: dict[str, dict[str, str]] = {}
            if source and source.socket and (cards or selections) and not blocked and page and destination == (page, tab.query):
                tokens = cast(PluginTokensController, connections[PLUGIN_TOKENS_CONNECTION_KEY])
                sender, login = source.account, source.session
                origin = await store.organization_for(params.code, sender)
                if origin and origin["id"] == member["id"]:

                    async def visible(anchors: dict[str, dict[str, str]]) -> dict[str, dict[str, str]]:
                        if not anchors:
                            return {}
                        published = await readable_cards(store, tokens, origin, sender, login, page, query, anchors)
                        return await readable_cards(store, tokens, member, account, session, page, query, published)

                    permitted = await visible(cards)
                    # A hover and a selection on the same record share the grant.
                    # Dialog capabilities never stand in for a record grant.
                    for side, card in permitted.items():
                        if card["kind"] != "dialog" and selections.get(side, {}).get("anchor") == card["anchor"]:
                            panels[side]["selection"] = selections.pop(side)["anchor"]
                    for side, selected in (await visible(selections)).items():
                        panels[side]["selection"] = selected["anchor"]
            visible_shell = dict(shell_snapshot)
            if "panels" in visible_shell:
                visible_shell["panels"] = {side: focus for side, focus in panels.items() if focus}
            previews = source.previews if source else {}
            visible_previews = {}
            if source and source.socket and previews and not blocked and page and destination == (page, tab.query):
                tokens = cast(PluginTokensController, connections[PLUGIN_TOKENS_CONNECTION_KEY])
                visible_previews = await readable_previews(
                    store, tokens, member, source, page, query, previews, account, session
                )
            if (
                registry.channels.get(socket) is channel
                and channel.view == params.view
                and channel.card_request == card_request
                and registry.leader_view(binding) == observed
            ):
                if destination and destination == (tab.page, tab.query):
                    tab.retained = destination
                source = registry.tabs.get(root or "")
                camera_access = bool(source and source.socket and not blocked and destination == (page, tab.query) and page)
                scope = registry.pointer_scope(binding) if params.pointers and (sharing or camera_access) else None
                epoch = None
                if scope:
                    epoch = registry.pointers.subscribe(binding, socket, tab.person, tab.name, scope, params.view)
                else:
                    registry.pointers.leave(binding)
                socket.send_volatile(
                    "follow_state",
                    {
                        "type": "follow_state",
                        "self": tab.person,
                        "view": params.view,
                        "revision": revision,
                        "readable": page is not None,
                        "pointer_epoch": epoch,
                        "mode_revision": registry.write_versions.get(binding, 0),
                        "can_take_lead": bool(source and source.draft_recovery),
                        "handover_leader": tab.handover_leader,
                        "handover_revision": tab.handover_revision,
                        "cooldown_ms": registry.cooldown_ms(binding),
                        "leader": leader,
                        "leader_id": source.person if source and not blocked else None,
                        "share_camera": sharing,
                        "shell": visible_shell if source and camera_access and source.shell is shell_snapshot else {},
                        "previews": visible_previews if camera_access and source and source.previews is previews else {},
                        "cards": permitted if camera_access and source and source.cards is cards else {},
                        "cameras": source.cameras if source and camera_access else {},
                        "blocked": blocked,
                        "destination": destination,
                    },
                )

        return EmptyResult()
