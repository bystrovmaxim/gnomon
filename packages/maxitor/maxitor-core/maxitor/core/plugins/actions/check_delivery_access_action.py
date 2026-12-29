"""Authorize one stored input without sending it or minting a worker credential."""

from typing import Any, Literal, cast

from maxitor.core.datamodel.plugins.event_installation import EventInstallationCoreEntity
from maxitor.core.extensions.event_intake import TargetParams
from maxitor.core.plugins.actions.resolve_event_subscriptions_action import (
    EventSubscriptionsParams,
    ResolveEventSubscriptionsAction,
)
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY
from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import PluginRegistryStorageWrapper
from maxitor.core.plugins.storage.plugins_storage import PLUGINS_CONNECTION_KEY, PluginsStorage
from maxitor.core.roles import AccountRole, EventWriterRole
from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID, PATH
from maxitor_plugin_sdk.events.subscription import select_input
from maxitor_plugin_sdk.installation_authority import InstallationAuthority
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


class DeliveryAccessParams(BaseParams):
    target: TargetParams = Field(description="Private evidence from the original queue position")
    skip: bool = Field(default=False, description="Check whether an administrator may explicitly resolve this head")


class DeliveryAccessResult(BaseResult):
    status: Literal["ready", "ended", "revoked", "incompatible", "unavailable"] = Field(description="Verified original authority")
    code: str = Field(default="", description="Organization address for an authorized recipient")
    release: str = Field(default="", description="Current compatible release identity")
    receiver: str = Field(default="", description="Approved path for this input kind")
    authority: InstallationAuthority | None = Field(default=None, description="Exact installation authorized for dispatch")


@meta(description="Verify a pending position against its original authority", domain=PluginsDomain)
@check_roles(AccountRole, EventWriterRole)
@connection(PluginsStorage, key=PLUGINS_CONNECTION_KEY, description="Installations under the caller's lifecycle guard")
@depends(ResolveEventSubscriptionsAction, mode=UseCase.extend, description="Recheck the exact provider and subscriber")
class CheckDeliveryAccessAction(BaseAction[DeliveryAccessParams, DeliveryAccessResult]):
    @result_instance("basis", str, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Distinguish a confirmed exact loss from an unverified input")
    async def basis_aspect(
        self, params: DeliveryAccessParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, str]:
        _ = state, box
        t = params.target
        if t.written_at < t.since:
            return {"basis": "incompatible"}
        if t.optional_period_id is None:
            return {"basis": "ordinary"}
        store = cast(PluginsStorage, connections[PLUGINS_CONNECTION_KEY])
        row = await store.event_period_evidence(t.organization, t.subscriber, t.writer, t.optional_period_id)
        if not row or t.grant or t.kind == "journal" or t.subscriber == JOURNAL_ID or t.writer == "core":
            return {"basis": "incompatible"}
        if (
            t.written_at < row.started_at or row.started_at < t.since
            or (row.event_name, row.channel.id, row.level.id, row.full_input) != (t.event, t.channel, t.level, t.kind == "any")
        ):
            return {"basis": "incompatible"}
        return {"basis": "revoked" if row.revoked_at else "optional"}

    @result_instance("basis", str, required=True)  # type: ignore[untyped-decorator]
    @result_instance("installation", EventInstallationCoreEntity, required=False)  # type: ignore[untyped-decorator]
    @result_instance("code", str, required=False)  # type: ignore[untyped-decorator]
    @regular_aspect("Preserve the first committed reason before closing an older subscriber lifetime")
    async def installation_aspect(
        self, params: DeliveryAccessParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        _ = box
        if state["basis"] in ("revoked", "incompatible"):
            return {"basis": state["basis"]}
        store = cast(PluginsStorage, connections[PLUGINS_CONNECTION_KEY])
        t = params.target
        org = await store.event_organization(str(t.organization))
        if not org or org.id != str(t.organization):
            return {"basis": "incompatible"}
        entries = await store.event_installations(t.organization, t.writer, recipient=t.subscriber)
        for row in entries:
            active = row.release.entity
            if active and active.plugin.entity and active.plugin.entity.passport_id == t.subscriber and row.since == t.since:
                return {"basis": state["basis"], "installation": row, "code": org.code}
        if await store.unsettled_event_losses(t.organization, t.subscriber):
            return {"basis": "incompatible"}
        return {"basis": "ended"}

    @result_instance("basis", str, required=True)  # type: ignore[untyped-decorator]
    @result_instance("installation", EventInstallationCoreEntity, required=False)  # type: ignore[untyped-decorator]
    @result_instance("code", str, required=False)  # type: ignore[untyped-decorator]
    @result_instance("receiver", str, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Find a current receiver under the exact original optional grant")
    async def optional_aspect(
        self, params: DeliveryAccessParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        receiver = ""
        if state["basis"] == "optional":
            t = params.target
            row = cast(EventInstallationCoreEntity, state["installation"])
            if row.optional:
                store = cast(PluginsStorage, connections[PLUGINS_CONNECTION_KEY])
                decision = await box.run(
                    ResolveEventSubscriptionsAction,
                    EventSubscriptionsParams(organization=t.organization, writer=t.writer, subscriber=row.id),
                    {REGISTRY: PluginRegistryStorageWrapper(store)},
                )
                for rule in decision.rules:
                    if rule.release == str(row.release.id) and rule.reason == "connected" and any(
                        match.period_id == t.optional_period_id for match in rule.matches
                    ):
                        receiver = rule.receiver
                        break
        return {**state, "receiver": receiver}

    @summary_aspect("Recheck the original projection independently of later wildcard preferences")
    async def access_summary(
        self, params: DeliveryAccessParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> DeliveryAccessResult:
        _ = box
        basis = state["basis"]
        if basis not in ("ordinary", "optional"):
            return DeliveryAccessResult.model_validate({"status": basis})
        t = params.target
        store = cast(PluginsStorage, connections[PLUGINS_CONNECTION_KEY])
        row = cast(EventInstallationCoreEntity, state["installation"])
        release = str(row.release.id)
        receiver = cast(str, state["receiver"])
        if t.subscriber == JOURNAL_ID:
            grant = row.grant.entity if row.grant else None
            if not grant or t.grant != grant.generation or t.written_at < grant.started_at or t.kind != "journal":
                return DeliveryAccessResult(status="ended")
            receiver = PATH
        elif basis == "ordinary" and row.subscriber and t.grant is None:
            rules = [r.declaration() for r in await store.event_rules(release, t.writer) if r.any_event == (t.kind == "any")]
            match = select_input(rules, t.writer, t.event, t.channel, t.level)
            if match and match[1] == t.kind and (row.required_since is None or t.written_at >= row.required_since):
                receiver = match[0]
        if not receiver:
            return DeliveryAccessResult(status="incompatible")
        if params.skip and await store.unsettled_event_losses(t.organization, t.subscriber):
            return DeliveryAccessResult(status="unavailable")
        return DeliveryAccessResult(
            status="ready", release=release, code=str(state["code"]), receiver=receiver,
            authority=InstallationAuthority(
                organization_id=t.organization, installation_id=row.id,
                release=row.release.id, enabled_since=row.since,
            ),
        )
