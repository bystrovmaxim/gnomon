"""Recheck an operator review while holding the same selection period as the sender."""

from __future__ import annotations

import hmac
import logging
from typing import Any, Literal, cast
from uuid import UUID

from maxitor.core.errors import ConflictError, NotAllowedError
from maxitor.core.plugins.actions.read_plugin_access_action import (
    AccessParams,
    LiveAccessResult,
    ReadPluginAccessAction,
)
from maxitor.core.plugins.actions.resolve_plugin_connections_action import Selection
from maxitor.core.plugins.plugin_tokens import PLUGIN_TOKENS_CONNECTION_KEY, PluginTokensController
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.reference_unavailable_error import ReferenceUnavailableError
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY
from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import PluginRegistryStorageWrapper
from maxitor.core.roles import AccountRole
from maxitor.core.storage.reference_operator_storage import REFERENCE_OPERATORS, ReferenceOperatorStorage

from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class AuthorizeReferenceInterventionParams(BaseParams):
    organization: UUID
    installation: UUID
    account: UUID
    command: Literal["retry", "repair"]
    operation_id: UUID
    generation: UUID
    attempt_id: UUID
    observed: Literal["reserved"]
    review: str


class AuthorizeReferenceInterventionResult(BaseResult):
    access: LiveAccessResult
    owner: Selection
    consumer: Selection
    address: str


@meta(description="Reauthorize the reviewed operation on the exact installation pair", domain=PluginsDomain)
@check_roles(AccountRole)
@connection(PluginRegistryStorageWrapper, key=REGISTRY, description="Selected releases in the caller's guarded period")
@connection(ReferenceOperatorStorage, key=REFERENCE_OPERATORS, description="Explicit permission for each command")
@connection(PluginTokensController, key=PLUGIN_TOKENS_CONNECTION_KEY, description="Verify the review")
@depends(ReadPluginAccessAction, mode=UseCase.include, description="Verify current administration")
class AuthorizeReferenceInterventionAction(BaseAction[AuthorizeReferenceInterventionParams, AuthorizeReferenceInterventionResult]):
    @result_instance("access", LiveAccessResult, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Reject revoked organization or intervention rights for every command")
    async def operator_aspect(
        self, params: AuthorizeReferenceInterventionParams, state: BaseState, box: ToolsBox, connections: Connections,
    ) -> dict[str, Any]:
        _ = state
        policy = cast(ReferenceOperatorStorage, connections[REFERENCE_OPERATORS])
        access = await box.run(
            ReadPluginAccessAction, AccessParams(organization=str(params.organization), account=str(params.account)),
            {REGISTRY: connections[REGISTRY]},
        )
        if ("administrator" not in access.roles or not policy.allows(params.organization, params.account, params.command)
                or not policy.allows(params.organization, params.account, "inspect")):
            logging.warning("Reference %s denied for %s on attempt %s", params.command, params.account, params.attempt_id)
            raise NotAllowedError("forbidden")
        return {"access": access}

    @summary_aspect("Match the reviewed generation and exact pair again, including version and activation periods")
    async def match_summary(
        self, params: AuthorizeReferenceInterventionParams, state: BaseState, box: ToolsBox, connections: Connections,
    ) -> AuthorizeReferenceInterventionResult:
        _ = box
        store = cast(PluginRegistryStorageWrapper, connections[REGISTRY])
        signer = cast(PluginTokensController, connections[PLUGIN_TOKENS_CONNECTION_KEY])
        access = cast(LiveAccessResult, state["access"])
        owner = next((s for s in access.selections if s.installation == str(params.installation)), None)
        if owner and owner.approved and owner.references.targets:
            for consumer in access.selections:
                if not consumer.approved or owner.passport_id not in access.providers(consumer.passport_id):
                    continue
                expected = signer.review_proof([
                    "reference", str(params.account), access.identity(owner), access.identity(consumer),
                    str(params.operation_id), str(params.generation), str(params.attempt_id), params.observed,
                    "cancelled" if params.command == "repair" else "unknown",
                ])
                if not hmac.compare_digest(params.review, expected):
                    continue
                process = await store.running(consumer.version_id, "backend")
                if not process or not process.address:
                    raise ReferenceUnavailableError("reference_unavailable")
                return AuthorizeReferenceInterventionResult(access=access, owner=owner, consumer=consumer, address=process.address)
        logging.warning("Stale or unproven reference review %s for %s", params.attempt_id, params.organization)
        raise ConflictError("reference_review_stale")
