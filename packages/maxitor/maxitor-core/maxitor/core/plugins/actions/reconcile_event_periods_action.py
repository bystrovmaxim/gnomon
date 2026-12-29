"""Recover committed access losses independently of queue heads, retries and new submissions."""

from datetime import UTC, datetime
from typing import Any, cast
from uuid import UUID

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

    @result_instance("targets", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("retry", bool, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Replay missed recipient closures by original installation interval outside a transaction")
    async def recipients_aspect(
        self, params: ReconcileParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        intake = cast(EventIntakeController, connections[INTAKE])
        store = cast(PluginRegistryStorage, connections[REGISTRY])
        retry = False
        if params.activating or intake.ended_recovery_needed:
            intake.ended_recovery_needed = False
            after: tuple[UUID, UUID] | None = None
            try:
                while rows := await store.removed_event_recipients(after, 100):
                    for organization, interval, plugin in rows:
                        grant = interval.grant.entity.generation if interval.grant and interval.grant.entity else None
                        await intake.ended(UUID(organization.id), plugin.passport_id, interval.since, grant)
                        after = UUID(organization.id), interval.id
                    if len(rows) < 100:
                        break
            except IntakeUnavailableError:
                intake.ended_recovery_needed = retry = True
            except BaseException:
                intake.ended_recovery_needed = True
                raise
        return {"targets": state["targets"], "retry": retry}

    @summary_aspect("Recheck committed order under each guard and record only the exact durable acknowledgement")
    async def reconcile_summary(
        self, params: ReconcileParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> ReconcileResult:
        _ = box
        store = cast(PluginRegistryStorage, connections[REGISTRY])
        intake = cast(EventIntakeController, connections[INTAKE])
        acknowledged = 0
        retry = bool(state["retry"])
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
                    confirmed = await intake.revoked(org, subscriber, ids)
                except IntakeUnavailableError:
                    retry = True
                    continue
                if confirmed != ids:
                    retry = True
                    continue
                await store.acknowledge_event_losses(org, ids, datetime.now(UTC))
                acknowledged += len(ids)
        return ReconcileResult(acknowledged=acknowledged, retry=retry)
