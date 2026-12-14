"""Publish the authorized page and read its roster changes."""

from typing import Literal, cast
from urllib.parse import unquote_plus

from maxitor.core.actions.account import EmptyResult
from maxitor.core.actions.organizations import OpenParams
from maxitor.core.domains import OrganizationDomain
from maxitor.core.plugins.plugin_tokens import PLUGIN_TOKENS_CONNECTION_KEY, PluginTokensController
from maxitor.core.plugins.storage.plugins_storage import PLUGINS_CONNECTION_KEY, PluginsStorage
from maxitor.core.presence.page_access import follow_capable, readable_page
from maxitor.core.presence.registry import PRESENCE_CONNECTION_KEY, PresenceRegistryController
from maxitor.core.presence.shared_anchors import CardAnchor, Pane, readable_cards
from maxitor.core.roles import AccountRole
from pydantic import BaseModel, Field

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


class CameraFrame(BaseModel):
    """The canvas point at the viewport centre and the absolute magnification."""

    x: float = Field(ge=-100_000_000, le=100_000_000, allow_inf_nan=False)
    y: float = Field(ge=-100_000_000, le=100_000_000, allow_inf_nan=False)
    zoom: float = Field(ge=0.1, le=4)


class ReadPresenceParams(OpenParams):
    page: str = Field(min_length=1, max_length=1024, pattern=r"^/[^?#]*$")
    view: int = Field(ge=0)
    active: bool = False
    query: str = Field(default="", max_length=2048, pattern=r"^[^#\r\n]*$")
    pointers: bool = False
    collaboration: bool = False
    draft_recovery: bool = False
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
            if sharing and params.cameras is not None:
                frames = {side: frame.model_dump() for side, frame in params.cameras.items()}
                if frames != tab.cameras:
                    tab.cameras = frames
                    registry.wake_followers(tab)
            if sharing and card_request == channel.card_request and params.cards is not None:
                proposed = {side: card.model_dump() for side, card in params.cards.items()}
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
            permitted = {}
            if source and source.socket and cards and not blocked and page and destination == (page, tab.query):
                tokens = cast(PluginTokensController, connections[PLUGIN_TOKENS_CONNECTION_KEY])
                origin = await store.organization_for(params.code, source.account)
                if origin and origin["id"] == member["id"]:
                    published = await readable_cards(store, tokens, origin, source.account, source.session, page, query, cards)
                    permitted = await readable_cards(store, tokens, member, account, session, page, query, published)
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
                        "cards": permitted if camera_access and source and source.cards is cards else {},
                        "cameras": source.cameras if source and camera_access else {},
                        "blocked": blocked,
                        "destination": destination,
                    },
                )

        return EmptyResult()
