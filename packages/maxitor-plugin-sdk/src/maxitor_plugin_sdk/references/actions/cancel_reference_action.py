"""Retire a definitively cancelled intent."""

from typing import cast

from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox
from maxitor_plugin_sdk.references.actions.apply_reference_step_action import (
    ApplyReferenceStepAction,
    ApplyReferenceStepParams,
    ApplyReferenceStepResult,
)
from maxitor_plugin_sdk.references.reference_bindings_controller import BINDINGS, ReferenceBindingsController
from maxitor_plugin_sdk.references.reference_settlement import ReferenceSettlement
from maxitor_plugin_sdk.references.references_domain import ReferencesDomain
from maxitor_plugin_sdk.references.storage.reference_owner_storage import OWNER, ReferenceOwnerStorage
from maxitor_plugin_sdk.roles import ServiceRole


class CancelReferenceParams(ReferenceSettlement, BaseParams):
    """Verified business input for cancel."""


class CancelReferenceResult(ApplyReferenceStepResult):
    """Current state and the original cancel outcome."""


@meta(description="Retire a definitively cancelled intent", domain=ReferencesDomain)
@check_roles(ServiceRole)
@connection(ReferenceOwnerStorage, key=OWNER, description="Plugin-local database")
@connection(ReferenceBindingsController, key=BINDINGS, description="Declared access bindings")
@depends(ApplyReferenceStepAction, mode=UseCase.include, description="Serialize and verify this cancel request")
class CancelReferenceAction(BaseAction[CancelReferenceParams, CancelReferenceResult]):
    @summary_aspect("Commit the protection and the cancel receipt together before acknowledging")
    async def cancel_summary(self, params: CancelReferenceParams, state: BaseState, box: ToolsBox, connections: Connections) -> CancelReferenceResult:
        store = cast(ReferenceOwnerStorage, connections[OWNER])
        request = ReferenceSettlement.model_validate(params.model_dump())
        await store.begin()
        try:
            result = await box.run(ApplyReferenceStepAction, ApplyReferenceStepParams(step="cancel", request=request), connections)
            await store.commit()
        except BaseException:
            await store.rollback()
            raise
        return CancelReferenceResult.model_validate(result.model_dump())
