"""Recover committed access losses independently of queue heads, retries and new submissions."""

from datetime import UTC, datetime
from typing import Any, cast
from uuid import UUID

from maxitor.core.extension_api.delivery import EndPeriodParams
from maxitor.core.extensions.event_intake import INTAKE, EventIntakeController, IntakeUnavailableError
from maxitor.core.plugins.event_authority_role import EventAuthorityRole
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from pydantic import Field

from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class ReconcileParams(BaseParams):
    activating: bool = Field(default=False, description="Activation already holds the exclusive deployment lock")


class ReconcileResult(BaseResult):
    acknowledged: int = Field(description="Number of committed revocations acknowledged durably")
    retry: bool = Field(description="At least one closure still needs acknowledgement")


@meta(description="Complete selective revocations after the authority transaction commits", domain=PluginsDomain)
@check_roles(EventAuthorityRole)
@connection(PluginRegistryStorage, key=REGISTRY, description="Durable loss and acknowledgement on the core connection")
@connection(EventIntakeController, key=INTAKE, description="Selected private events binding")
class ReconcileEventPeriodsAction(BaseAction[ReconcileParams, ReconcileResult]):
    @result_instance("targets", list, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Find only organizations and recipients with outstanding obligations")
    async def targets_aspect(
        self, params: ReconcileParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        _ = params, state, box
        store = cast(PluginRegistryStorage, connections[REGISTRY])
        pending = await store.unsettled_event_losses()
        return {"targets": list(dict.fromkeys((row.organization_id, plugin.passport_id) for row, plugin in pending))}

    @summary_aspect("Recheck committed order under each guard and record only the exact durable acknowledgement")
    async def reconcile_summary(
        self, params: ReconcileParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> ReconcileResult:
        _ = box
        store = cast(PluginRegistryStorage, connections[REGISTRY])
        intake = cast(EventIntakeController, connections[INTAKE])
        acknowledged = 0
        retry = False
        for org, subscriber in cast(list[tuple[UUID, str]], state["targets"]):
            async with store.transaction():
                if not params.activating:
                    await store.deployment_guard()
                await store.lifecycle_guard(str(org), exclusive=True)
                rows = await store.unsettled_event_losses(org, subscriber)
                ids = tuple(row.id for row, _plugin in rows)
                if not ids:
                    continue
                try:
                    reply = await intake.reconcile(EndPeriodParams(organization=org, subscriber=subscriber, periods=ids))
                except IntakeUnavailableError:
                    retry = True
                    continue
                if reply.periods != ids:
                    retry = True
                    continue
                await store.acknowledge_event_losses(org, ids, datetime.now(UTC))
                acknowledged += len(ids)
        return ReconcileResult(acknowledged=acknowledged, retry=retry)
