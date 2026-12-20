"""Read only visible cards of the selected installation."""

from typing import Any, cast

from maxitor_plugin_sdk import references as ref
from maxitor_plugin_sdk.roles import AdministratorRole, MemberRole
from pydantic import Field, SecretStr

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox

from .card_domain import CardDomain
from .card_storage import CardStorage
from .card_view import CardView
from .choice_gateway import ChoiceGateway
from .passport import SOURCE_TYPE
from .read_card_action import ReadCardAction, ReadCardParams


class ListCardsParams(BaseParams):
    """The current organization comes from the verified path."""


class ListCardsResult(BaseResult):
    cards: tuple[CardView, ...] = Field(serialization_alias="items", description="Visible business cards with independent slots")


@meta(description="Read cards as the current member, including the delegated task picker", domain=CardDomain)
@check_roles(MemberRole)
@connection(CardStorage, key=ref.CONSUMER, description="Card and local reference tables")
@connection(ref.ReferenceGateway, key=ref.REFERENCE_GATEWAY, description="Current organization")
@connection(ChoiceGateway, key="choices", description="The local identity of an authorized delegated read")
@depends(ReadCardAction, mode=UseCase.extend, description="Read current links for visible cards")
class ListCardsAction(BaseAction[ListCardsParams, ListCardsResult]):
    @result_instance("local", ref.ReferenceProvider, required=True)
    @regular_aspect("Resolve the authenticated installation without starting a second delegation")
    @context_requires("user.organization", "user.credential", "user.delegated")
    async def local_aspect(self, params: ListCardsParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView) -> dict[str, Any]:
        code = str(ctx.get("user.organization"))
        if ctx.get("user.delegated"):
            provider = await cast(ChoiceGateway, connections["choices"]).delegated_installation(code)
        else:
            provider = await cast(ref.ReferenceGateway, connections[ref.REFERENCE_GATEWAY]).discover(
                code, cast(SecretStr, ctx.get("user.credential")),
            )
        return {"local": provider}

    @summary_aspect("Hide private project records before projecting their slots")
    @context_requires("user.user_id", "user.roles")
    async def cards_summary(self, params: ListCardsParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView) -> ListCardsResult:
        local = cast(ref.ReferenceProvider, state["local"])
        store = cast(CardStorage, connections[ref.CONSUMER])
        result = []
        await store.begin()
        try:
            admission = await store.reference_admission(local.organization_id, local.consumer_organization_plugin_id)
            if not admission or admission.state.current_state != "open":
                raise ref.ReferenceRefusalError("reference_unavailable", 409)
            cards = await store.cards(local.organization_id)
            for card in cards:
                if SOURCE_TYPE == "project" and str(card.creator_id) != str(ctx.get("user.user_id")) and AdministratorRole not in ctx.get("user.roles"):
                    continue
                view = await box.run(ReadCardAction, ReadCardParams(card=card), {ref.CONSUMER: store})
                result.append(view)
            await store.commit()
        except BaseException:
            await store.rollback()
            raise
        return ListCardsResult(cards=tuple(result))
