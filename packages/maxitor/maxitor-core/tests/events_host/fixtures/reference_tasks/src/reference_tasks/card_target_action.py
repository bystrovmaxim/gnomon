"""Tasks can also own a protected target used by Calendar."""

from typing import cast

from maxitor_plugin_sdk import references as ref
from maxitor_plugin_sdk.roles import MemberRole

from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox

from .card_domain import CardDomain
from .card_storage_wrapper import CardStorageWrapper
from .passport import DECLARED


@meta(description="Require the public task to exist before resolving its lifetime", domain=CardDomain)
@check_roles(MemberRole)
@connection(CardStorageWrapper, key=ref.OWNER, description="Ongoing task transaction")
class CardTargetAction(BaseAction[ref.ReferenceAccessParams, ref.ReferenceAccessResult]):
    @summary_aspect("Provide a registered internal destination only for opening a saved link")
    async def access_summary(self, params: ref.ReferenceAccessParams, state: BaseState, box: ToolsBox, connections: Connections) -> ref.ReferenceAccessResult:
        store = cast(CardStorageWrapper, connections[ref.OWNER])
        cards = await store.cards(params.organization_id, params.target_key, lock=True)
        if not cards or params.target_type not in DECLARED.targets:
            return ref.ReferenceAccessResult(allowed=False)
        panel = ref.ReferencePanel(path="/items", query={"task": params.target_key}) if params.purpose == "open" else None
        return ref.ReferenceAccessResult(allowed=True, panel=panel)
