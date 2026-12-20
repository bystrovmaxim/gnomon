"""Accept a trusted loss or fresh authorization for an exact optional event scope."""

from typing import cast
from uuid import UUID, uuid4

from maxitor.core.plugins.actions.resolve_event_subscriptions_action import (
    EventSubscriptionsParams,
    ResolveEventSubscriptionsAction,
)
from maxitor.core.plugins.event_authority_role import EventAuthorityRole
from maxitor.core.plugins.event_scope import EventScope
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from pydantic import Field

from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class EventAccessParams(BaseParams):
    organization: UUID = Field(description="Organization of both installations")
    scope: EventScope = Field(description="Both endpoints and the exact public input")
    period_id: UUID = Field(description="Expected open ID for a loss or latest revoked ID for a grant")
    grant: bool = Field(strict=True, description="True only for a fresh core authorization")


class EventAccessResult(BaseResult):
    changed: bool = Field(description="The trusted decision changed coverage")
    period_id: UUID | None = Field(default=None, description="Ended identity or newly opened successor")


@meta(description="Confirm an exact loss or restore access under the lifecycle guard", domain=PluginsDomain)
@check_roles(EventAuthorityRole)
@connection(PluginRegistryStorage, key=REGISTRY, description="Core-owned transaction for trusted access changes")
@depends(ResolveEventSubscriptionsAction, mode=UseCase.extend, description="Validate current eligibility for a fresh grant")
class ConfirmEventAccessAction(BaseAction[EventAccessParams, EventAccessResult]):
    @summary_aspect("Commit the exact loss with its recovery obligation or create one eligible successor")
    async def confirm_summary(self, params: EventAccessParams, state: BaseState, box: ToolsBox, connections: Connections) -> EventAccessResult:
        _ = state
        store = cast(PluginRegistryStorage, connections[REGISTRY])
        organization = str(params.organization)
        async with store.transaction():
            await store.deployment_guard(organization=organization)
            instant = await store.organization_lock(organization)
            if params.grant:
                reviewed = await box.run(
                    ResolveEventSubscriptionsAction,
                    EventSubscriptionsParams(organization=params.organization, subscriber=params.scope.subscriber),
                    {REGISTRY: store},
                )
                if any(match.period_id == params.period_id and match.scope == params.scope
                       for rule in reviewed.rules for match in rule.revoked):
                    successor = params.scope.period(params.organization, uuid4(), instant)
                    await store.open_event_period(successor)
                    return EventAccessResult(changed=True, period_id=successor.id)
            else:
                current = await store.event_periods(params.organization, None, params.scope.subscriber)
                if any(period.organization_id == params.organization and period.id == params.period_id
                       and period.ended_at is None and EventScope.from_period(period) == params.scope for period in current):
                    await store.revoke_event_period(params.organization, params.period_id, instant)
                    return EventAccessResult(changed=True, period_id=params.period_id)
        return EventAccessResult(changed=False)
