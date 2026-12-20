"""Offer current targets from the use declared in the consumer's own passport."""

from typing import cast

from maxitor_plugin_sdk import references as ref
from maxitor_plugin_sdk.roles import MemberRole
from pydantic import Field, SecretStr

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox

from .card_domain import CardDomain
from .choice_gateway import ChoiceGateway
from .passport import DECLARED, SOURCE_TYPE
from .selection import Selection


class SelectionParams(BaseParams):
    relation: str = Field(description="Declared relation")
    key: str | None = Field(default=None, max_length=128, description="An exact opaque key when selecting directly")


class SelectionResult(BaseResult):
    choices: tuple[Selection, ...] = Field(default=(), serialization_alias="items", description="Available targets")
    target: ref.ReferenceObject | None = Field(default=None, description="An exact selected lifetime")
    title: str | None = Field(default=None, description="Visible title")
    author: str | None = Field(default=None, description="Visible author")


@meta(description="Resolve exact lifetimes through the public owner protocol", domain=CardDomain)
@check_roles(MemberRole)
@connection(ref.ReferenceGateway, key=ref.REFERENCE_GATEWAY, description="Member-authorized target selection")
@connection(ChoiceGateway, key="choices", description="Original plugin list reads")
class SelectionAction(BaseAction[SelectionParams, SelectionResult]):
    @summary_aspect("Hide unavailable uses and exclude targets that disappeared after the authorized list read")
    @context_requires("user.organization", "user.credential")
    async def choices_summary(self, params: SelectionParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView) -> SelectionResult:
        gateway = cast(ref.ReferenceGateway, connections[ref.REFERENCE_GATEWAY])
        labels = cast(ChoiceGateway, connections["choices"])
        code, token = str(ctx.get("user.organization")), cast(SecretStr, ctx.get("user.credential"))
        use = next((use for use in DECLARED.uses if use.relation == params.relation), None)
        if not use:
            raise ref.ReferenceRefusalError("not_found", 404)
        try:
            provider = await gateway.discover(code, token, use.owner)
        except ref.ReferenceRefusalError as error:
            if error.status == 404 and params.key is None:
                return SelectionResult()
            raise
        if params.key:
            target = await gateway.resolve(code, token, provider, ref.ReferenceTargetRequest(
                type=use.target, key=params.key, source=SOURCE_TYPE, relation=use.relation,
            ))
            return SelectionResult(target=target, title=params.key, author=provider.owner)
        choices = []
        for label in await labels.labels(code, token, provider, use.target):
            try:
                target = await gateway.resolve(code, token, provider, ref.ReferenceTargetRequest(
                    type=use.target, key=label.key, source=SOURCE_TYPE, relation=use.relation,
                ))
            except ref.ReferenceRefusalError as error:
                if error.status == 404:
                    continue
                raise
            choices.append(Selection(target=target, title=label.title, author=label.author))
        return SelectionResult(choices=tuple(choices))
