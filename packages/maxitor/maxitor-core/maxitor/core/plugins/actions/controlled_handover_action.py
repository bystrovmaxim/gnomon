"""Confirm outgoing work and validate all incoming events before activation."""

from __future__ import annotations

from typing import Any, cast
from uuid import UUID, uuid4

from maxitor.core.extensions.event_intake import INTAKE, EventIntakeController
from maxitor.core.plugins.actions.apply_event_periods_action import ApplyEventPeriodsAction, ApplyEventPeriodsParams
from maxitor.core.plugins.actions.review_handover_action import ReviewHandoverAction, ReviewHandoverParams
from maxitor.core.plugins.handover_controller import HandoverController
from maxitor.core.plugins.installer_role import InstallerRole
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID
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


class HandoverParams(BaseParams):
    organization: UUID = Field(description="Organization whose selection changes")
    installation: UUID = Field(description="Continuous installation")
    source: UUID = Field(description="Expected active version")
    target: UUID = Field(description="Already prepared version")
    digest: str = Field(pattern="^[0-9a-f]{64}$", description="Reviewed replacement wheel")


class HandoverResult(BaseResult):
    switched: bool = Field(description="The installation now runs the target")
    blocked: dict[str, int] = Field(default_factory=dict, description="Incompatible pending types and counts")


@meta(description="Switch a prepared compatible fixture after confirming all outgoing facts", domain=PluginsDomain)
@check_roles(InstallerRole)
@depends(ReviewHandoverAction, mode=UseCase.extend, description="Check the replacement before the pause and under the final lock")
@depends(ApplyEventPeriodsAction, mode=UseCase.extend, description="Commit the coverage delta with the selection")
@connection(PluginRegistryStorage, key=REGISTRY, description="Installer-owned version data and selection")
@connection(EventIntakeController, key=INTAKE, description="Inspect pending inputs in the live events binding")
@connection(HandoverController, key="handover", description="Private control scoped to this version change")
class ControlledHandoverAction(BaseAction[HandoverParams, HandoverResult]):
    @result_instance("blocked", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("updated", str, required=True)  # type: ignore[untyped-decorator]
    @result_instance("review", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("done", bool, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Resolve both releases before closing admission on the old installation")
    async def prepare_aspect(
        self, params: HandoverParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        _ = state
        control = cast(HandoverController, connections["handover"])
        control.authorize(params)
        store = cast(PluginRegistryStorage, connections[REGISTRY])
        async with store.transaction():
            await store.deployment_guard()
            await store.lifecycle_guard(str(params.organization), exclusive=False)
            current = await store.handover_installation(params.organization, params.installation)
            target = await store.handover_version(params.target, current.plugin_id)
            if target.sha256 != params.digest:
                raise ValueError("target changed")
            if current.plugin_version_id == str(params.target) and control.committed:
                return {"done": True, "updated": "", "review": (), "blocked": {}}
            if current.plugin_version_id != str(params.source):
                raise ValueError("source changed")
            await store.handover_version(params.source, current.plugin_id)
            journal = target.plugin.entity and target.plugin.entity.passport_id == JOURNAL_ID
            grant = await control.approval(params) if journal else None
            proposal = ReviewHandoverParams(
                organization=params.organization, installation=current.id, version=target.id, generation=grant,
                peer_approval=None if journal else await control.peer_approval(params),
            )
            decision = await box.run(
                ReviewHandoverAction, proposal, {REGISTRY: store, INTAKE: connections[INTAKE]},
            )
            review, pending = decision.review, decision.pending
            return {
                "done": False, "updated": str(current.updated_at),
                "review": (params, grant, review.effects, pending.evidence), "blocked": pending.blocked,
            }

    @summary_aspect("Drain outside the intake locks and keep the pause until commit or rollback")
    async def switch_summary(
        self, params: HandoverParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> HandoverResult:
        if state["done"]:
            return HandoverResult(switched=True)
        if state["blocked"]:
            return HandoverResult(switched=False, blocked=cast(dict[str, int], state["blocked"]))
        store = cast(PluginRegistryStorage, connections[REGISTRY])
        control = cast(HandoverController, connections["handover"])
        sender = control.control
        proof = await sender.pause(str(params.organization), str(uuid4()), control.timeout)
        try:
            async with store.transaction():
                key = str(params.organization)
                await store.deployment_guard(organization=key)
                changed = await store.organization_lock(key)
                control.authorize(params)
                current = await store.handover_installation(params.organization, params.installation)
                if (
                    current.plugin_version_id != str(params.source)
                    or str(current.updated_at) != state["updated"]
                    or not await sender.valid(proof)
                ):
                    raise ValueError("stale installation or writer confirmation")
                source = await store.handover_version(params.source, current.plugin_id, lock=True)
                target = await store.handover_version(params.target, current.plugin_id, lock=True)
                if target.sha256 != params.digest or not target.plugin.entity:
                    raise ValueError("stale target")
                plugin = target.plugin.entity.passport_id
                grant = await control.approval(params) if plugin == JOURNAL_ID else None
                proposal = ReviewHandoverParams(
                    organization=params.organization, installation=current.id, version=target.id, generation=grant,
                    peer_approval=None if plugin == JOURNAL_ID else await control.peer_approval(params),
                )
                decision = await box.run(
                    ReviewHandoverAction, proposal, {REGISTRY: store, INTAKE: connections[INTAKE]},
                )
                review, pending = decision.review, decision.pending
                if pending.blocked:
                    return HandoverResult(switched=False, blocked=pending.blocked)
                if (params, grant, review.effects, pending.evidence) != state["review"]:
                    raise ValueError("stale handover effects")
                await store.copy_organization(params.organization, source, target)
                control.authorize(params)
                if not await sender.valid(proof):
                    raise ValueError("writer restarted during copy")
                await store.update(
                    "organization_plugin",
                    {"organization_id": key, "id": current.id},
                    {"plugin_version_id": target.id, "updated_at": changed},
                    changed,
                    None,
                    type(self).__name__,
                )
                await box.run(
                    ApplyEventPeriodsAction,
                    ApplyEventPeriodsParams(
                        organization=params.organization, changed_at=changed,
                        selections=review.selections, candidate=review.candidate,
                    ),
                    {REGISTRY: store},
                )
            control.committed = True
            sender.switched(proof)
            return HandoverResult(switched=True)
        finally:
            if not control.committed:
                sender.resume(proof)
