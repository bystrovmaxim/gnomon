"""Publish the authorized page and read its roster changes."""

import re
from typing import Annotated, Any, Literal, cast
from urllib.parse import unquote_plus

from maxitor.core.actions.account import EmptyResult
from maxitor.core.actions.organizations import OpenParams
from maxitor.core.domains import OrganizationDomain
from maxitor.core.plugins.plugin_tokens import PLUGIN_TOKENS_CONNECTION_KEY, PluginTokensController
from maxitor.core.plugins.storage.plugins_storage import PLUGINS_CONNECTION_KEY, PluginsStorage
from maxitor.core.presence.live import Tab
from maxitor.core.presence.registry import PRESENCE_CONNECTION_KEY, PresenceRegistryController
from maxitor.core.presence.shared_anchors import CardAnchor, Pane
from maxitor.core.presence.sharing import Viewer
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


def _public_query(query: str) -> str:
    """Keep editor and sign-in links local while sharing filters and time."""
    fields = []
    for field in query.split("&"):
        key = unquote_plus(field.partition("=")[0])
        if (key not in {"edit", "methods"} and not key.startswith("_")) or re.fullmatch(
            r"_installation_[a-z][a-z0-9_]{0,30}=[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}", field,
        ):
            fields.append(field)
    return "&".join(fields)


def _publish(
    registry: PresenceRegistryController, tab: Tab, params: ReadPresenceParams, latest: bool, sharing: bool
) -> None:
    if latest and tab.draft_recovery != params.draft_recovery:
        tab.draft_recovery = params.draft_recovery
        registry.wake_followers(tab)
    if not sharing:
        return
    if latest and params.shell is not None:
        shell = params.shell.model_dump(exclude_none=True, by_alias=True)
        roster = registry.pages.get((tab.organization, tab.page)) if tab.page else None
        if shell.get("menu") != "person" or not roster or shell.get("person") not in roster.people:
            shell.pop("person", None)
        if shell != tab.shell:
            tab.shell = shell
            registry.wake_followers(tab)
    if params.cameras is not None:
        frames: dict[str, dict[str, Any]] = {
            side: frame.model_dump(exclude_none=True) for side, frame in params.cameras.items()
        }
        if frames != tab.cameras:
            tab.cameras = frames
            registry.wake_followers(tab)
    if latest and params.cards is not None:
        proposed: dict[str, dict[str, Any]] = {
            side: card.model_dump(by_alias=True, exclude_none=True) for side, card in params.cards.items()
        }
        if proposed != tab.cards:
            tab.cards = proposed
            registry.wake_followers(tab)


def _subscribed_epoch(
    registry: PresenceRegistryController, socket: SocketChannelController, binding: str, tab: Tab,
    params: ReadPresenceParams, enabled: bool,
) -> int | None:
    scope = registry.pointer_scope(binding) if params.pointers and enabled else None
    if scope:
        return registry.pointers.subscribe(binding, socket, tab.person, tab.name, scope, params.view)
    registry.pointers.leave(binding)
    return None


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
        viewer = Viewer(
            store,
            cast(PluginTokensController, connections[PLUGIN_TOKENS_CONNECTION_KEY]),
            member,
            account,
            session,
            registry.page_access,
        )
        query = _public_query(params.query)
        page = await viewer.readable(params.page, query)
        if registry.channels.get(socket) is not channel or params.view < channel.view:
            return EmptyResult()
        registry.update(socket, page, params.view, activity, query)
        binding = channel.binding
        if not params.collaboration or binding not in registry.tabs:
            return EmptyResult()

        tab = registry.tabs[binding]
        sharing = registry.shares_camera(binding)
        _publish(registry, tab, params, card_request == channel.card_request, sharing)
        snapshot = await viewer.snapshot(registry, binding, tab, page)
        if (
            registry.channels.get(socket) is not channel
            or channel.view != params.view
            or channel.card_request != card_request
            or registry.leader_view(binding) != snapshot.observed
        ):
            return EmptyResult()

        if snapshot.destination and snapshot.destination == (tab.page, tab.query):
            tab.retained = snapshot.destination
        overlays = snapshot.current_overlays(registry)
        camera_access = overlays is not None
        epoch = _subscribed_epoch(registry, socket, binding, tab, params, sharing or camera_access)
        socket.send_volatile(
            "follow_state",
            {
                "type": "follow_state",
                "self": tab.person,
                "view": params.view,
                "readable": page is not None,
                "pointer_epoch": epoch,
                "mode_revision": registry.write_versions.get(binding, 0),
                "handover_leader": tab.handover_leader,
                "handover_revision": tab.handover_revision,
                "cooldown_ms": registry.cooldown_ms(binding),
                "share_camera": sharing,
                **snapshot.payload(overlays),
            },
        )

        return EmptyResult()
