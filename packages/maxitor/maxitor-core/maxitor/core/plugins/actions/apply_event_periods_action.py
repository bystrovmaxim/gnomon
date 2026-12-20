"""Apply an approved selection's interval delta on its existing registry transaction."""

from datetime import datetime
from typing import Any, cast
from uuid import UUID, uuid4

from maxitor.core.plugins.actions.plan_event_change_action import PlanEventChangeAction, PlanEventChangeParams
from maxitor.core.plugins.actions.resolve_event_subscriptions_action import (
    EventSubscriptionsParams,
    ResolveEventSubscriptionsAction,
)
from maxitor.core.plugins.actions.resolve_plugin_connections_action import Selection
from maxitor.core.plugins.event_scope import EventScope
from maxitor.core.plugins.installer_role import InstallerRole
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY
from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import PluginRegistryStorageWrapper
from maxitor.core.roles import AccountRole
from pydantic import Field

from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class ApplyEventPeriodsParams(BaseParams):
    organization: UUID = Field(description="Organization under the exclusive lifecycle guard")
    changed_at: datetime = Field(description="Same organization clock instant as the approved selection")
    selections: tuple[Selection, ...] = Field(default=(), description="Selection immediately before the authorized change")
    candidate: Selection | None = Field(default=None, description="Exact authorized replacement of one endpoint")
    attempt: UUID | None = Field(default=None, description="Installer's review identity")
    started: datetime | None = Field(default=None, description="Instant the installer review opened")


class ApplyEventPeriodsResult(BaseResult):
    opened: tuple[UUID, ...] = Field(description="New interval identities")
    closed: tuple[UUID, ...] = Field(description="Planned endings after successful preflight")


@meta(description="Update coverage with a validated organization selection", domain=PluginsDomain)
@check_roles(AccountRole, InstallerRole)
@connection(PluginRegistryStorageWrapper, key=REGISTRY, description="Current selection transaction")
@depends(PlanEventChangeAction, mode=UseCase.extend, description="Restrict the delta to the reviewed replacement")
@depends(ResolveEventSubscriptionsAction, mode=UseCase.extend, description="Recheck inbound and outbound coverage")
class ApplyEventPeriodsAction(BaseAction[ApplyEventPeriodsParams, ApplyEventPeriodsResult]):
    @result_instance("opened", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("closed", tuple, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Collapse equivalent declarations and retain continuous intervals by concrete scope")
    async def delta_aspect(self, params: ApplyEventPeriodsParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        _ = state
        if params.candidate:
            if not params.candidate.installation:
                raise ValueError("cannot commit an uninstalled event selection")
            reviewed = await box.run(PlanEventChangeAction, PlanEventChangeParams(
                organization=params.organization, selections=params.selections, candidate=params.candidate,
            ), connections)
            decision = reviewed.after
        else:
            decision = await box.run(
                ResolveEventSubscriptionsAction,
                EventSubscriptionsParams(organization=params.organization, attempt=params.attempt, started=params.started),
                connections,
            )
        wanted = {match.scope for rule in decision.rules for match in rule.matches}
        current = {match.scope: match.period_id for match in decision.current}
        return {
            "opened": tuple(sorted(wanted - current.keys())),
            "closed": tuple(current[scope] for scope in sorted(current.keys() - wanted)),
        }

    @summary_aspect("End lost matches and give returning or newly eligible inputs fresh identities")
    async def apply_summary(self, params: ApplyEventPeriodsParams, state: BaseState, box: ToolsBox, connections: Connections) -> ApplyEventPeriodsResult:
        _ = box
        store = cast(PluginRegistryStorageWrapper, connections[REGISTRY])
        closed = cast(tuple[UUID, ...], state["closed"])
        if closed:
            await store.end_event_periods(params.organization, closed, params.changed_at)
        opened = []
        for scope in cast(tuple[EventScope, ...], state["opened"]):
            period = scope.period(params.organization, uuid4(), params.changed_at)
            await store.open_event_period(period)
            opened.append(period.id)
        return ApplyEventPeriodsResult(opened=tuple(opened), closed=closed)
