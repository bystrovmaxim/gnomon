"""Use an authorized provider list without reading the provider's database."""

from typing import Any, cast

from maxitor_plugin_sdk.moments import MOMENT_PATTERN
from maxitor_plugin_sdk.roles import MemberRole
from pydantic import Field, SecretStr

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox

from ..dashboard_domain import DashboardDomain
from ..provider_gateway import Item, ItemUnavailableError, ProviderGatewayController, ProviderUnavailableError


class ItemParams(BaseParams):
    item_id: str = Field(min_length=1, max_length=200, description="Exact key inherited from the selected item")
    at: str | None = Field(default=None, pattern=MOMENT_PATTERN, description="Panel moment for the title")


class ItemResult(BaseResult):
    key: str = Field(description="Readable item key")
    title: str = Field(description="Current item title")


@meta(description="Show one accessible item title on its attached dashboard", domain=DashboardDomain)
@check_roles(MemberRole)
@connection(ProviderGatewayController, key="provider", description="Request-bound provider calls")
class ReadItemAction(BaseAction[ItemParams, ItemResult]):
    @regular_aspect("Require the optional connection and the specific attachment before accessing the list")
    @context_requires("user.organization", "user.credential")
    async def attachment_aspect(self, params: ItemParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView) -> dict[str, Any]:
        _ = params, state, box
        gateway = cast(ProviderGatewayController, connections["provider"])
        access = await gateway.availability(str(ctx.get("user.organization")), cast(SecretStr, ctx.get("user.credential")))
        if not access.available or not access.attachments.get("item-dashboard"):
            raise ItemUnavailableError
        return {}

    @result_instance("item", Item, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Follow provider cursors until the exact key is returned or the authorized list ends")
    @context_requires("user.organization", "user.credential")
    async def match_aspect(self, params: ItemParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView) -> dict[str, Item]:
        _ = state, box
        gateway = cast(ProviderGatewayController, connections["provider"])
        after = None
        seen: set[str] = set()
        while True:
            page = await gateway.items(str(ctx.get("user.organization")), cast(SecretStr, ctx.get("user.credential")), after, params.at)
            for item in page.entries:
                if item.key == params.item_id:
                    return {"item": item}
            after = page.next
            if after is None:
                raise ItemUnavailableError
            if not after or after in seen:
                raise ProviderUnavailableError
            seen.add(after)

    @summary_aspect("Recheck the attachment after the remote read and return only its key and title")
    @context_requires("user.organization", "user.credential")
    async def title_summary(self, params: ItemParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView) -> ItemResult:
        _ = params, box
        gateway = cast(ProviderGatewayController, connections["provider"])
        access = await gateway.availability(str(ctx.get("user.organization")), cast(SecretStr, ctx.get("user.credential")))
        if not access.available or not access.attachments.get("item-dashboard"):
            raise ItemUnavailableError
        item = cast(Item, state["item"])
        return ItemResult(key=item.key, title=item.title)
