"""Edit local card text and keep existing links and lifetimes."""

from typing import cast
from uuid import UUID

from maxitor_plugin_sdk import references as ref
from maxitor_plugin_sdk.check_installation_write_action import (
    CheckInstallationWriteAction,
    CheckInstallationWriteParams,
)
from maxitor_plugin_sdk.installation_write_storage import WRITE
from maxitor_plugin_sdk.roles import MemberRole
from pydantic import Field, SecretStr

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox

from .card_access_action import CardAccessAction
from .card_domain import CardDomain
from .card_storage import CardStorage
from .card_view import CardView
from .read_card_action import ReadCardAction, ReadCardParams


class EditCardParams(BaseParams):
    source: ref.ReferenceObject = Field(description="Observed lifetime")
    title: str = Field(min_length=1, max_length=200, description="Display name")
    text: str = Field(max_length=8192, description="Replacement card text")


class EditCardResult(CardView, BaseResult):
    """The visible record after the local edit."""


@meta(description="Edit a card without replacing any attachment", domain=CardDomain)
@check_roles(MemberRole)
@connection(CardStorage, key=ref.CONSUMER, description="Local card and versions")
@connection(ref.ReferenceGateway, key=ref.REFERENCE_GATEWAY, description="Verify the reader's tab")
@depends(CardAccessAction, mode=UseCase.include, description="Current edit access")
@depends(CheckInstallationWriteAction, mode=UseCase.include, description="Require the signed installation under the organization lock")
@depends(ReadCardAction, mode=UseCase.include, description="Return the new local version")
class EditCardAction(BaseAction[EditCardParams, EditCardResult]):
    @summary_aspect("Update the exact local lifetime and preserve stable slot versions")
    @context_requires("user.user_id", "user.organization", "user.credential")
    async def edit_summary(self, params: EditCardParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView) -> EditCardResult:
        store = cast(CardStorage, connections[ref.CONSUMER])
        gateway = cast(ref.ReferenceGateway, connections[ref.REFERENCE_GATEWAY])
        code, bearer = str(ctx.get("user.organization")), cast(SecretStr, ctx.get("user.credential"))
        local = await gateway.discover(code, bearer)
        await gateway.require_writable(code, bearer)
        await store.begin()
        try:
            admission = await store.reference_admission(local.organization_id, local.consumer_organization_plugin_id)
            if not admission or admission.state.current_state != "open":
                raise ref.ReferenceRefusalError("reference_unavailable", 409)
            await box.run(CheckInstallationWriteAction, CheckInstallationWriteParams(
                organization_id=local.organization_id, installation_id=local.consumer_organization_plugin_id,
            ), {WRITE: store})
            access = await box.run(CardAccessAction, ref.SourceAccessParams(
                organization_id=local.organization_id, source=params.source, purpose="edit",
            ), {ref.CONSUMER: store})
            if not access.allowed:
                raise ref.ReferenceRefusalError("not_found", 404)
            card, = await store.cards(local.organization_id, params.source.key)
            saved = card.model_copy(update={"title": params.title, "body": params.text})
            await store.change(saved, UUID(str(ctx.get("user.user_id"))), "edit")
            result = await box.run(ReadCardAction, ReadCardParams(card=saved), {ref.CONSUMER: store})
            await store.commit()
        except BaseException:
            await store.rollback()
            raise
        return EditCardResult.model_validate(result.model_dump())
