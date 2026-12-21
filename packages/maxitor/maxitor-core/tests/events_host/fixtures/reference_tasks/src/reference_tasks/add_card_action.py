"""Create a card with persistent slots and, for Tasks, its public target lifetime."""

from datetime import UTC, datetime
from typing import Any, cast
from uuid import UUID, uuid4

from maxitor_plugin_sdk import references as ref
from maxitor_plugin_sdk.check_installation_write_action import (
    CheckInstallationWriteAction,
    CheckInstallationWriteParams,
)
from maxitor_plugin_sdk.installation_write_storage import WRITE
from maxitor_plugin_sdk.roles import MemberRole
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

from .card_core_entity import CardCoreEntity
from .card_domain import CardDomain
from .card_storage import CardStorage
from .card_view import CardView
from .passport import DECLARED, SLOTS, SOURCE_TYPE
from .read_card_action import ReadCardAction, ReadCardParams


class AddCardParams(BaseParams):
    key: str = Field(pattern=r"^[\x20-\x7e]{1,128}$", description="Case-sensitive public key")
    title: str = Field(min_length=1, max_length=200, description="Display name")
    text: str = Field(default="", max_length=8192, description="Local card text")


class AddCardResult(CardView, BaseResult):
    """The newly created card and initially empty slots."""


@meta(description="Create a card and its exact lifetimes in one transaction", domain=CardDomain)
@check_roles(MemberRole)
@connection(CardStorage, key=ref.CONSUMER, description="Card and local reference tables")
@connection(ref.ReferenceGateway, key=ref.REFERENCE_GATEWAY, description="Organization and write authority")
@depends(CheckInstallationWriteAction, mode=UseCase.include, description="Require the signed installation under the organization lock")
@depends(ReadCardAction, mode=UseCase.include, description="Project the saved record")
class AddCardAction(BaseAction[AddCardParams, AddCardResult]):
    @result_instance("local", ref.ReferenceProvider, required=True)
    @regular_aspect("Require the current installation and a writable tab")
    @context_requires("user.organization", "user.credential")
    async def local_aspect(self, params: AddCardParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView) -> dict[str, Any]:
        gateway = cast(ref.ReferenceGateway, connections[ref.REFERENCE_GATEWAY])
        code, bearer = str(ctx.get("user.organization")), cast(SecretStr, ctx.get("user.credential"))
        provider = await gateway.discover(code, bearer)
        await gateway.require_writable(code, bearer)
        return {"local": provider}

    @summary_aspect("Bind stable slot identities at creation and expose tasks to other consumers")
    @context_requires("user.user_id")
    async def create_summary(self, params: AddCardParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView) -> AddCardResult:
        local = cast(ref.ReferenceProvider, state["local"])
        org, consumer = local.organization_id, local.consumer_organization_plugin_id
        actor, now = UUID(str(ctx.get("user.user_id"))), datetime.now(UTC)
        source = ref.ReferenceObject(type=SOURCE_TYPE, key=params.key, lifetime=uuid4())
        store = cast(CardStorage, connections[ref.CONSUMER])
        await store.begin()
        try:
            admission = await store.reference_admission(org, consumer)
            if not admission or admission.state.current_state != "open":
                raise ref.ReferenceRefusalError("reference_unavailable", 409)
            await box.run(CheckInstallationWriteAction, CheckInstallationWriteParams(
                organization_id=local.organization_id, installation_id=local.consumer_organization_plugin_id,
            ), {WRITE: store})
            if await store.cards(org, params.key, lock=True):
                raise ref.ReferenceRefusalError("card_exists", 409)
            card = CardCoreEntity(
                organization_id=org, id=source.lifetime, public_key=params.key, creator_id=actor,
                title=params.title, body=params.text, revision=1, created_at=now, updated_at=now,
            )
            await store.change(card, actor, "create")
            await store.create_reference_source(org, consumer, source)
            for relation, key, _ in SLOTS:
                await store.create_reference_slot(org, card.id, relation, ref.ReferenceSlot(id=uuid4(), key=key, version=0))
            if DECLARED.targets:
                await store.create_reference_target(ref.ReferenceTargetCoreEntity.partial(
                    organization_id=org, id=card.id, owner_organization_plugin_id=consumer,
                    target_type=source.type, target_key=source.key, closed_at=None, created_at=now, updated_at=None,
                ))
            result = await box.run(ReadCardAction, ReadCardParams(card=card), {ref.CONSUMER: store})
            await store.commit()
        except BaseException:
            await store.rollback()
            raise
        return AddCardResult.model_validate(result.model_dump())
