"""Publish a movement from the tab that owns the current group view."""

from typing import cast

from maxitor.core.actions.account import EmptyResult
from maxitor.core.actions.organizations import OpenParams
from maxitor.core.domains import OrganizationDomain
from maxitor.core.presence.pointers import Position, Sample
from maxitor.core.presence.registry import PRESENCE_CONNECTION_KEY, PresenceRegistryController
from maxitor.core.roles import AccountRole
from pydantic import Field

from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox
from aoa.fastapi import SocketChannelController


class MovePointerParams(OpenParams):
    epoch: int = Field(ge=1)
    view: int = Field(ge=0)
    seq: int = Field(ge=0, le=2**53 - 1)
    point: Position | None
    click: bool = Field(default=False, strict=True)


@meta(description="Relay an authorized pointer movement to participating tabs", domain=OrganizationDomain)
@check_roles(AccountRole)
@connection(SocketChannelController, key="socket", description="The originating channel")
@connection(PresenceRegistryController, key=PRESENCE_CONNECTION_KEY, description="Current tab subscriptions")
class MovePointerAction(BaseAction[MovePointerParams, EmptyResult]):
    @summary_aspect("Filter the position by the sender and recipient record grants")
    async def pointer_summary(
        self, params: MovePointerParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> EmptyResult:
        registry = cast(PresenceRegistryController, connections[PRESENCE_CONNECTION_KEY])
        socket = cast(SocketChannelController, connections["socket"])
        channel = registry.channels.get(socket)
        if not channel or not channel.binding:
            return EmptyResult()
        relay = registry.pointers
        sender = relay.begin(channel.binding, params.epoch, params.view, params.seq)
        if not sender or sender.socket is not socket:
            return EmptyResult()
        _, _, page, query = sender.scope
        point = params.point
        if params.click and point is None:
            return EmptyResult()
        moved = registry.clock()
        # For the live organization's own surface the page grant already authorizes the single organization
        # anchor. All other identities, including historical organizations, use the data owner's snapshot.
        common = (
            page == "/core/settings/organization"
            and query == ""
            and point is not None
            and point.pane == "one"
            and point.anchor == f"organization:{params.code}"
        )
        check_code = params.code if point and not common else None
        relay.publish(Sample(sender, params.seq, moved, point, None, check_code, params.click))
        return EmptyResult()
