"""Project a guarded registry snapshot for a single member or service."""

from __future__ import annotations

from dataclasses import replace
from typing import Any, cast
from uuid import UUID

from maxitor.core.errors import OrganizationNotFoundError
from maxitor.core.plugins.actions.resolve_plugin_connections_action import (
    ConnectionDecisionResult,
    ConnectionParams,
    ResolvePluginConnectionsAction,
    Selection,
)
from maxitor.core.plugins.entities import OrganizationPluginCoreEntity, PluginVersionCoreEntity
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY
from maxitor.core.plugins.storage.plugin_registry_storage_wrapper import PluginRegistryStorageWrapper
from maxitor.core.plugins.tree_builder import Node, TreeRefusedError, visible
from maxitor.core.roles import AccountRole
from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID
from maxitor_plugin_sdk.installation_authority import InstallationAuthority
from pydantic import Field

from aoa.action_machine.auth import GuestRole
from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class AccessParams(BaseParams):
    organization: str = Field(description="Organization under the shared lifecycle guard")
    account: str | None = Field(description="Active account, absent for a service")
    administration: bool = Field(default=False, description="Include inactive selections for an administrator's review")


class LiveAccessResult(BaseResult):
    organization: str = Field(description="Locked organization")
    membership: str = Field(description="Membership and its current period")
    roles: tuple[str, ...] = Field(description="Current member or service roles")
    selections: tuple[Selection, ...] = Field(description="Enabled releases")
    decision: ConnectionDecisionResult = Field(description="Internal resolution of the graph")
    authorities: dict[str, InstallationAuthority] = Field(description="Current credentials by installation")
    reinstalled: frozenset[str] = Field(description="Owners whose unbound object links are ambiguous")

    @property
    def shown(self) -> list[Node]:
        return visible(self.decision.visible, frozenset(self.roles))

    def by_id(self, passport: str) -> Selection:
        for item in self.selections:
            if item.passport_id == passport and item.state == "enabled" and item.name in self.decision.owners:
                return item
        raise OrganizationNotFoundError("not_found")

    def named(self, name: str) -> Selection:
        for item in self.selections:
            if item.name == name:
                return self.by_id(item.passport_id)
        raise OrganizationNotFoundError("not_found")

    def providers(self, consumer: str) -> tuple[str, ...]:
        return tuple(
            edge.provider
            for edge in self.decision.connections
            if edge.consumer == consumer and edge.reason == "connected"
        )

    def identity(self, item: Selection) -> list[Any]:
        return [
            self.organization,
            self.membership,
            list(self.roles),
            item.passport_id,
            item.installation,
            item.version_id,
            item.period.isoformat() if item.period else None,
            item.generation,
        ]

    def direct_periods(self, item: Selection) -> list[Any]:
        return [self.identity(self.by_id(key)) for key in self.providers(item.passport_id)]


@meta(description="Read current plugin authority within an organization", domain=PluginsDomain)
@check_roles(AccountRole, GuestRole)
@connection(PluginRegistryStorageWrapper, key=REGISTRY, description="Current transaction, without lifecycle control")
@depends(ResolvePluginConnectionsAction, mode=UseCase.include, description="Resolve current direct connections")
class ReadPluginAccessAction(BaseAction[AccessParams, LiveAccessResult]):
    """One batch per kind of fact, independent of the number of visible items."""

    @result_instance("membership", str, required=True)  # type: ignore[untyped-decorator]
    @result_instance("roles", tuple, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Require a current membership period for every human principal")
    async def membership_aspect(self, params: AccessParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        _ = state, box
        if params.account is None:
            if params.administration:
                raise OrganizationNotFoundError("not_found")
            return {"membership": "service", "roles": ("service",)}
        store = cast(PluginRegistryStorageWrapper, connections[REGISTRY])
        user = await store.active_member(params.organization, params.account)
        if not user or (params.administration and not user.is_admin):
            raise OrganizationNotFoundError("not_found")
        return {
            "membership": user.id + "/" + (user.updated_at or user.created_at).isoformat(),
            "roles": ("member", "administrator") if user.is_admin else ("member",),
        }

    @result_instance("membership", str, required=True)  # type: ignore[untyped-decorator]
    @result_instance("roles", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("rows", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("versions", dict, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Read current selections and their releases in batches")
    async def releases_aspect(self, params: AccessParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        _ = box
        store = cast(PluginRegistryStorageWrapper, connections[REGISTRY])
        rows = [row for row in await store.selections(params.organization) if params.administration or row.state.current_state == "enabled"]
        versions = {v.id: v for v in await store.releases([r.plugin_version_id for r in rows])}
        return {"roles": state["roles"], "membership": state["membership"], "rows": rows, "versions": versions}

    @result_instance("membership", str, required=True)  # type: ignore[untyped-decorator]
    @result_instance("roles", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("selected", tuple, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Bind live release periods and the approval for the exact protected release")
    async def selections_aspect(self, params: AccessParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        _ = box
        store = cast(PluginRegistryStorageWrapper, connections[REGISTRY])
        rows = cast(list[OrganizationPluginCoreEntity], state["rows"])
        versions = cast(dict[str, PluginVersionCoreEntity], state["versions"])
        grant = (
            await store.journal_access(params.organization)
            if any(
                v.event_journals.ids or (v.plugin.entity and v.plugin.entity.passport_id == JOURNAL_ID)
                for v in versions.values()
            )
            else None
        )
        selected = []
        for row in rows:
            version = versions.get(row.plugin_version_id)
            if (
                row.organization_id != params.organization
                or not row.is_field_loaded("created_at")
                or not version
                or version.plugin.id != row.plugin_id
                or not version.plugin.entity
            ):
                raise OrganizationNotFoundError("not_found")
            protected = bool(version.event_journals.ids) or version.plugin.entity.passport_id == JOURNAL_ID
            generation = None
            if (
                protected
                and grant
                and str(grant.organization_plugin.id) == row.id
                and str(grant.plugin_version.id) == version.id
                and grant.wheel_digest == version.sha256
            ):
                generation = str(grant.generation)
            selected.append(
                replace(
                    Selection.from_release(version, params.organization, protected),
                    installation=row.id,
                    state=row.state.current_state,
                    period=row.updated_at or row.created_at,
                    approved=not protected or generation is not None,
                    generation=generation,
                )
            )
        return {"membership": state["membership"], "roles": state["roles"], "selected": tuple(selected)}

    @result_instance("membership", str, required=True)  # type: ignore[untyped-decorator]
    @result_instance("roles", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("selected", tuple, required=True)  # type: ignore[untyped-decorator]
    @result_instance("authorities", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("reinstalled", frozenset, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Bind live credentials to uninterrupted enabled periods and identify ambiguous object links")
    async def authority_aspect(
        self, params: AccessParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        _ = box
        if params.administration or not state["selected"]:
            return {**state, "authorities": {}, "reinstalled": frozenset()}
        store = cast(PluginRegistryStorageWrapper, connections[REGISTRY])
        organization = UUID(params.organization)
        periods = await store.access_periods(organization)
        active = {row.id: row for row in periods if row.state.current_state == "enabled"}
        removed = {row.plugin_id for row in periods if row.state.current_state == "removed"}
        authorities = {}
        reinstalled = set()
        for item in cast(tuple[Selection, ...], state["selected"]):
            first = active.get(item.installation)
            if not first or not item.period or first.valid_from_at > item.period:
                raise OrganizationNotFoundError("not_found")
            if first.plugin_id in removed:
                reinstalled.add(item.name)
            authorities[item.installation] = InstallationAuthority(
                organization_id=organization, installation_id=UUID(item.installation),
                release=UUID(item.version_id), enabled_since=first.valid_from_at,
            )
        return {**state, "authorities": authorities, "reinstalled": frozenset(reinstalled)}

    @summary_aspect("Resolve available APIs independently of individual navigation targets")
    async def access_summary(self, params: AccessParams, state: BaseState, box: ToolsBox, connections: Connections) -> LiveAccessResult:
        _ = connections
        selected = cast(tuple[Selection, ...], state["selected"])
        try:
            decision = await box.run(
                ResolvePluginConnectionsAction, ConnectionParams(organization=params.organization, selections=selected)
            )
        except TreeRefusedError:
            raise OrganizationNotFoundError("not_found") from None
        return LiveAccessResult(
            organization=params.organization,
            membership=cast(str, state["membership"]),
            roles=cast(tuple[str, ...], state["roles"]),
            selections=selected,
            decision=decision,
            authorities=cast(dict[str, InstallationAuthority], state["authorities"]),
            reinstalled=cast(frozenset[str], state["reinstalled"]),
        )
