"""Project a visible local card with its exact current slots."""

from typing import cast

from maxitor_plugin_sdk import references as ref
from maxitor_plugin_sdk.roles import MemberRole
from pydantic import Field

from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox

from .card_core_entity import CardCoreEntity
from .card_domain import CardDomain
from .card_storage_wrapper import CardStorageWrapper
from .card_view import CardView
from .passport import CAPTION, DECLARED, SLOTS, SOURCE_TYPE
from .slot_view import SlotView


class ReadCardParams(BaseParams):
    card: CardCoreEntity = Field(description="Authorized local card")


class ReadCardResult(CardView, BaseResult):
    """Card and link identities."""


@meta(description="Read current generations, never historical target content", domain=CardDomain)
@check_roles(MemberRole)
@connection(CardStorageWrapper, key=ref.CONSUMER, description="Local card and generations")
class ReadCardAction(BaseAction[ReadCardParams, ReadCardResult]):
    @summary_aspect("Show the declared slot order, including slots cleared by a prior edit")
    async def read_summary(self, params: ReadCardParams, state: BaseState, box: ToolsBox, connections: Connections) -> ReadCardResult:
        store = cast(CardStorageWrapper, connections[ref.CONSUMER])
        card = params.card
        org = card.organization_id
        rows = await store.reference_slots(org, card.id)
        slots = {(row.relation, row.slot_key): row for row in rows}
        views = []
        for relation, key, label in SLOTS:
            row = slots[relation, key]
            use = next(use for use in DECLARED.uses if use.relation == relation)
            current = await store.reference_attachment(org, row.id)
            target = None
            pending = False
            if current:
                target = ref.ReferenceObject(type=current.target_type, key=current.target_key, lifetime=current.reference_target_id)
                operations = await store.reference_operations(org, slot=row.id, generation=current.id)
                for operation in operations:
                    pending |= any(step.acknowledged_at is None for step in await store.reference_steps(org, operation.id))
            views.append(SlotView(
                relation=relation, label=label, owner=use.owner, target=target, pending=pending,
                slot=ref.ReferenceSlot(id=row.id, key=key, version=row.slot_version),
            ))
        return ReadCardResult(
            source=ref.ReferenceObject(type=SOURCE_TYPE, key=card.public_key, lifetime=card.id),
            title=card.title, text=card.body, author="Creator", caption=CAPTION, slots=tuple(views),
        )
