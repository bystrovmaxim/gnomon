# packages/maxitor/maxitor-core/maxitor/core/plugins/actions/list_plugins_action.py
"""
ListPluginsAction — the page Settings → Plugins: both tabs and their counts, for one search.

::

    GET /api/v1/organizations/{code}/plugins?query=   {installed, removed, marketplace, private, counts}

The search looks through the title, the name, the passport's id and the description, case aside, on both tabs at
once, so each tab's count says how many match there (FR-030). It runs in the database, not in the browser. A private
plugin of another organization is never read (FR-013).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, cast
from uuid import UUID

from maxitor.core.errors import OrganizationNotFoundError
from maxitor.core.extensions.event_intake import INTAKE, EventIntakeController
from maxitor.core.plugins.actions.administrator import administered, administrator_verdict, fits_core, registry
from maxitor.core.plugins.actions.admit_requirements import display_requirements
from maxitor.core.plugins.actions.extension_requirement_schema import ExtensionRequirementSchema
from maxitor.core.plugins.actions.inspect_plugin_change_action import (
    InspectParams,
    InspectPluginChangeAction,
    OptionalDependencySchema,
)
from maxitor.core.plugins.plugin_tokens import PLUGIN_TOKENS_CONNECTION_KEY, PluginTokensController
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.removal_inspection_controller import REMOVAL_INSPECTION, RemovalInspectionController
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from maxitor.core.roles import AccountRole
from pydantic import Field

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.context.ctx_constants import Ctx
from aoa.action_machine.intents.access_control import Verdict
from aoa.action_machine.intents.access_decide import access_decide
from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.depends import UseCase, depends
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.model.base_schema import BaseSchema
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class ListParams(BaseParams):
    """The organization and the search."""

    code: str = Field(min_length=1, max_length=200, description="The organization's address code")
    query: str = Field(default="", max_length=200, description="The search; empty shows everything")


class DependencySchema(BaseSchema):
    """A plugin a version needs, and whether the organization has it."""

    passport_id: str = Field(description="The needed plugin's passport id")
    installed: bool = Field(description="Whether it is installed in the organization, enabled or disabled")


class RemovalSchema(BaseSchema):
    """One accepted removal, preserving the original decision even after a later installation."""

    requested_by: str | None = Field(description="Administrator's display name at the time of the request, if known")
    requested_at: datetime = Field(description="When the administrator committed removal")
    completed_at: datetime | None = Field(description="When the installer verified and committed completion")
    remaining_records: int | None = Field(ge=0, description="Remaining managed records, or unknown")
    resumed: bool = Field(description="A worker took over an earlier run")


class InstalledSchema(BaseSchema):
    """An installation keeps its identity when it moves into history."""

    installation_id: str = Field(description="Stable identity of this installation across release changes")
    removal: RemovalSchema | None = Field(default=None, description="History of an accepted removal, excluding Drops")

    passport_id: str = Field(description="The plugin's passport id")
    name: str = Field(description="The plugin's name")
    title: str = Field(description="The plugin's title")
    description: str = Field(description="The plugin's description")
    version: str = Field(description="The version the organization runs")
    state: str = Field(description="installing, enabled, disabled, failed, removing or removed")
    reason: str | None = Field(description="Why the install failed; empty otherwise")
    purl: str = Field(description="The version's source")
    installed_by: str = Field(description="The name of the administrator who installed it")
    installed_at: datetime = Field(description="When the install was asked for")
    optional_dependencies: tuple[OptionalDependencySchema, ...] = Field(
        default=(), description="Optional connections in both directions"
    )
    extension_requirements: list[ExtensionRequirementSchema] = Field(
        description="Required extensions and their active releases"
    )
    depends_on: list[str] = Field(description="The passport ids of the plugins it needs")
    withdrawn: bool = Field(description="Whether the marketplace withdrew the plugin; it keeps working here")
    private: bool = Field(description="Whether it is the organization's private plugin")


class CardSchema(BaseSchema):
    """A card of the Marketplace tab."""

    passport_id: str = Field(description="The plugin's passport id; pending.<id> while a private version waits")
    name: str = Field(description="The plugin's name")
    title: str = Field(description="The plugin's title")
    description: str = Field(description="The plugin's description")
    version: str = Field(description="The version offered")
    purl: str = Field(description="The version's source")
    private: bool = Field(description="Whether it is the organization's private plugin")
    state: str = Field(description="active; or draft and rejected for a private version still waiting or refused")
    reason: str | None = Field(description="Why a private version waits or was refused")
    fits_core: bool = Field(description="Whether the version fits this core")
    optional_dependencies: tuple[OptionalDependencySchema, ...] = Field(
        default=(), description="Optional connections in both directions"
    )
    extension_requirements: list[ExtensionRequirementSchema] = Field(
        description="Required extensions and their active releases"
    )
    dependencies: list[DependencySchema] = Field(description="The plugins it needs")


class CountsSchema(BaseSchema):
    """How many match on each tab."""

    installed: int = Field(description="Plugins of the organization not removed")
    marketplace: int = Field(description="Cards of the marketplace, private ones included")


class ListResult(BaseResult):
    """Both tabs."""

    installed: list[InstalledSchema] = Field(description="The organization's plugins not removed")
    removed: list[InstalledSchema] = Field(description="The removed ones, kept in the history")
    marketplace: list[CardSchema] = Field(description="Public versions the organization may install")
    private: list[CardSchema] = Field(description="The organization's own plugins, ready, waiting or refused")
    counts: CountsSchema = Field(description="How many match on each tab")


@dataclass(frozen=True)
class Catalog:
    organization: UUID
    installed: list[dict[str, Any]]
    offered: list[dict[str, Any]]
    pending: list[dict[str, Any]]
    states: dict[str, str]
    needs: dict[str, list[str]]
    requirements: dict[str, list[ExtensionRequirementSchema]]
    optional: dict[str, tuple[OptionalDependencySchema, ...]]


@meta(
    description="The page Settings → Plugins: installed plugins and the marketplace, for one search",
    domain=PluginsDomain,
)
@check_roles(AccountRole)
@connection(RemovalInspectionController, key=REMOVAL_INSPECTION, description="Bounded progress for visible removals")
@connection(EventIntakeController, key=INTAKE, description="Optional event change inspection")
@connection(PluginTokensController, key=PLUGIN_TOKENS_CONNECTION_KEY, description="Review proposals for this release")
@depends(
    InspectPluginChangeAction, mode=UseCase.include, description="Project optional connections for visible releases"
)
@connection(PluginRegistryStorage, key=REGISTRY, description="The schema plugins")
class ListPluginsAction(BaseAction[ListParams, ListResult]):
    """
    AI-CORE-BEGIN
    ROLE: Give the page both tabs.
    CONTRACT: Only an active administrator; everything matches the search on both tabs; counts per tab.
    INVARIANTS: Never reads another organization's private plugin.
    AI-CORE-END
    """

    @access_decide("Let through only an active administrator of the organization")
    @context_requires(Ctx.User.user_id)
    async def administrator_access_decide(self, params: ListParams, box: ToolsBox, connections: Connections, ctx: ContextView) -> Verdict:
        """The same refusal as for a made-up address."""
        _ = box
        return await administrator_verdict(connections, params.code, str(ctx.get(Ctx.User.user_id)))

    @result_instance("catalog", Catalog, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Read one consistent selection and only the offers the administrator may see")
    @context_requires(Ctx.User.user_id)
    async def catalog_aspect(self, params: ListParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView) -> dict[str, Catalog]:
        _ = state
        store = registry(connections)
        async with store.transaction():
            identity = await administered(connections, params.code, str(ctx.get(Ctx.User.user_id)))
            await store.lifecycle_guard(identity["id"], exclusive=False)
            organization = await administered(connections, params.code, str(ctx.get(Ctx.User.user_id)))
            if identity["id"] != organization["id"]:
                raise OrganizationNotFoundError("not_found")
            rows = await store.installed(organization["id"], params.query)
            offered = await store.offered(organization["id"], params.query)
            waiting = await store.private_pending(organization["id"], params.query)
            states = await store.live_states(organization["id"])
            needs: dict[str, list[str]] = {}
            version_ids = [r["version_id"] for r in rows] + [c["version_id"] for c in offered]
            inspection = await box.run(
                InspectPluginChangeAction,
                InspectParams(
                    organization=organization["id"], offers=tuple(c["version_id"] for c in offered), operation="catalog"
                ),
                {REGISTRY: store, INTAKE: connections[INTAKE], PLUGIN_TOKENS_CONNECTION_KEY: connections[PLUGIN_TOKENS_CONNECTION_KEY]},
            )
            requirements = await display_requirements(store, version_ids)
            for dependency in await store.dependencies(version_ids):
                needs.setdefault(dependency["version_id"], []).append(dependency["passport_id"])
        return {"catalog": Catalog(
            UUID(organization["id"]), rows, offered, waiting, states, needs, requirements, inspection.optional,
        )}

    @result_instance("catalog", Catalog, required=True)  # type: ignore[untyped-decorator]
    @result_instance("removals", dict, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Read visible progress once after releasing the registry transaction")
    async def progress_aspect(
        self, params: ListParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        _ = params, box
        catalog = cast(Catalog, state["catalog"])
        accepted = {
            UUID(row["row_id"]): row for row in catalog.installed
            if row.get("requested_at") and (row["state"] == "removing" or (row["state"] == "removed" and row.get("completed_at")))
        }
        pending = tuple(key for key, row in accepted.items() if row["state"] == "removing")
        inspector = cast(RemovalInspectionController, connections[REMOVAL_INSPECTION])
        try:
            progress = await inspector.progress(catalog.organization, pending) if pending else {}
        except (OSError, ValueError):
            progress = {}
        removals = {}
        for key, row in accepted.items():
            complete = row["state"] == "removed"
            count = 0 if complete else None
            result = progress.get(key)
            if (not complete and result and result.available
                    and result.organization == catalog.organization and result.installation == key):
                count = result.remaining_records
            removals[str(key)] = RemovalSchema(
                requested_by=row["requested_by"], requested_at=row["requested_at"],
                completed_at=row["completed_at"] if complete else None, remaining_records=count, resumed=row["resumed"],
            )
        return {"catalog": catalog, "removals": removals}

    @result_instance("catalog", Catalog, required=True)  # type: ignore[untyped-decorator]
    @result_instance("installed", list, required=True)  # type: ignore[untyped-decorator]
    @result_instance("removed", list, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Keep removed installations separate from the current dependency graph")
    async def installed_aspect(self, params: ListParams, state: BaseState, box: ToolsBox, connections: Connections) -> dict[str, Any]:
        _ = params, box, connections
        catalog = cast(Catalog, state["catalog"])
        removals = cast(dict[str, RemovalSchema], state["removals"])
        live: list[InstalledSchema] = []
        removed: list[InstalledSchema] = []
        for row in catalog.installed:
            key = row["version_id"]
            inactive = row["state"] == "removed"
            item = InstalledSchema(
                installation_id=row["row_id"], removal=removals.get(row["row_id"]),
                passport_id=row["passport_id"],
                name=row["name"],
                title=row["title"],
                description=row["description"],
                version=row["version"],
                state=row["state"],
                reason=row["reason"],
                purl=row["purl"],
                installed_by=row["installed_by_name"],
                installed_at=row["installed_at"],
                extension_requirements=catalog.requirements.get(key, []),
                depends_on=catalog.needs.get(key, []),
                optional_dependencies=() if inactive else catalog.optional.get(key, ()),
                withdrawn=row["plugin_state"] == "withdrawn",
                private=bool(row["private"]),
            )
            (removed if inactive else live).append(item)
        return {"catalog": catalog, "installed": live, "removed": removed}

    @summary_aspect("Show matching public and private releases with required and optional relationships separated")
    async def list_summary(self, params: ListParams, state: BaseState, box: ToolsBox, connections: Connections) -> ListResult:
        _ = params, box, connections
        catalog = cast(Catalog, state["catalog"])
        live = cast(list[InstalledSchema], state["installed"])
        public: list[CardSchema] = []
        own: list[CardSchema] = []
        for private, card in [
            *((row["owner_organization_id"] is not None, row) for row in catalog.offered),
            *((True, row) for row in catalog.pending),
        ]:
            key = card["version_id"]
            item = CardSchema(
                passport_id=card["passport_id"],
                name=card["name"],
                title=card["title"],
                description=card["description"],
                version=card["version"],
                purl=card["purl"],
                private=private,
                state=card.get("state", "active"),
                reason=card.get("reason"),
                fits_core=fits_core(card.get("core_range")),
                extension_requirements=catalog.requirements.get(key, []),
                optional_dependencies=catalog.optional.get(key, ()),
                dependencies=[
                    DependencySchema(passport_id=d, installed=catalog.states.get(d) in ("enabled", "disabled"))
                    for d in catalog.needs.get(key, [])
                ],
            )
            (own if private else public).append(item)
        return ListResult(
            installed=live,
            removed=cast(list[InstalledSchema], state["removed"]),
            marketplace=public,
            private=own,
            counts=CountsSchema(installed=len(live), marketplace=len(public) + len(own)),
        )
