"""Keep changes to a business card and its protected links in the same transaction."""

from datetime import UTC, datetime
from typing import cast
from uuid import UUID

from maxitor_plugin_sdk import references as ref
from maxitor_plugin_sdk.roles import MemberRole

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox

from .card_domain import CardDomain
from .card_storage_wrapper import CardStorageWrapper
from .passport import DECLARED, SOURCE_TYPE


@meta(description="Advance the card revision or delete the guarded lifetime", domain=CardDomain)
@check_roles(MemberRole)
@connection(CardStorageWrapper, key=ref.CONSUMER, description="Business and consumer tables")
@depends(ref.GuardReferenceRemovalAction, mode=UseCase.extend, description="Protect tasks used by Calendar")
class WriteCardAction(BaseAction[ref.WriteReferenceSourceParams, ref.WriteReferenceSourceResult]):
    @summary_aspect("Keep a failed task deletion from removing its Notes link")
    @context_requires("user.user_id")
    async def write_summary(self, params: ref.WriteReferenceSourceParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView) -> ref.WriteReferenceSourceResult:
        store = cast(CardStorageWrapper, connections[ref.CONSUMER])
        cards = await store.cards(params.organization_id, params.source.key, lock=True)
        if not cards or cards[0].id != params.source.lifetime:
            return ref.WriteReferenceSourceResult(accepted=False)
        if params.action == "remove" and DECLARED.targets:
            admission = await store.reference_admission(params.organization_id)
            if not admission or admission.state.current_state != "open":
                return ref.WriteReferenceSourceResult(accepted=False)
            await box.run(ref.GuardReferenceRemovalAction, ref.GuardReferenceRemovalParams(
                organization_id=params.organization_id, owner_organization_plugin_id=admission.organization_plugin_id,
                target_type=SOURCE_TYPE, targets=(params.source,), changed_at=datetime.now(UTC),
            ), {ref.OWNER: store})
        await store.change(cards[0], UUID(str(ctx.get("user.user_id"))), params.action)
        return ref.WriteReferenceSourceResult(accepted=True)
