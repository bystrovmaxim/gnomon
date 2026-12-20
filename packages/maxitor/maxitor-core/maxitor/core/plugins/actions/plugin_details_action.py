# packages/maxitor/maxitor-core/maxitor/core/plugins/actions/plugin_details_action.py
"""
PluginDetailsAction — the details panel: what a version's passport and schema.yaml say, its wheel, its schema.

::

    GET /api/v1/organizations/{code}/plugins/{passport_id}   {..., tables, schema_name, deployed} | 404

The tables are read from the wheel the store keeps — read, never run. "Deployed" says whether installing builds the
schema or only adds the plugin; it names no other organization. A private plugin of another organization answers 404,
the same as one that does not exist.
"""

from __future__ import annotations

from importlib.metadata import version
from typing import Any, cast

from maxitor.core.errors import OrganizationNotFoundError
from maxitor.core.extensions.event_intake import INTAKE, EventIntakeController
from maxitor.core.plugins.actions.administrator import administered, administrator_verdict, fits_core, registry
from maxitor.core.plugins.actions.admit_requirements import display_requirements
from maxitor.core.plugins.actions.extension_requirement_schema import ExtensionRequirementSchema
from maxitor.core.plugins.actions.inspect_plugin_change_action import (
    InspectParams,
    InspectPluginChangeAction,
    InspectResult,
    OptionalDependencySchema,
)
from maxitor.core.plugins.actions.list_plugins_action import DependencySchema
from maxitor.core.plugins.actions.request_install_action import PluginParams
from maxitor.core.plugins.event_preview import event_preview
from maxitor.core.plugins.event_preview_schema import EventPreviewSchema
from maxitor.core.plugins.plugin_tokens import PLUGIN_TOKENS_CONNECTION_KEY, PluginTokensController
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor.core.plugins.reference_use_decision import ReferenceUseDecision
from maxitor.core.plugins.schema_name import schema_name_of
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from maxitor.core.plugins.storage.wheel_storage import WHEELS_CONNECTION_KEY, WheelStorage
from maxitor.core.plugins.wheel import WheelRefusedError, read_wheel
from maxitor.core.roles import AccountRole
from maxitor_plugin_sdk.events.journal_policy import JOURNAL_ID
from maxitor_plugin_sdk.plugin_schema import PluginSchemaError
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
from aoa.action_machine.model import BaseAction, BaseResult, BaseState
from aoa.action_machine.model.base_schema import BaseSchema
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class SectionSchema(BaseSchema):
    """A section the plugin adds to the organization's tree."""

    title: str = Field(description="The section's title")
    path: str = Field(description="Its path inside the plugin's pages")


class PluginPageSchema(BaseSchema):
    title: str = Field(description="Page label")
    path: tuple[str, ...] = Field(description="Declared parent labels within the plugin")
    roles: tuple[str, ...] = Field(description="Declared page audience")


class DetailsResult(BaseResult):
    """The details panel."""

    reference_targets: tuple[str, ...] = Field(default=(), description="Types protected by this exact release")
    reference_uses: tuple[ReferenceUseDecision, ...] = Field(default=(), description="Current protected uses in both directions")
    reference_installation: str | None = Field(default=None, description="Selected owner for separate operator inspection")
    pages: tuple[PluginPageSchema, ...] = Field(description="Declared standalone pages")
    required_by: tuple[str, ...] = Field(description="Enabled consumers blocking disablement")
    required_versions: dict[str, str] = Field(description="Required provider version ranges")
    event_access: EventPreviewSchema | None = Field(default=None, description="Reviewed incoming event scope")
    passport_id: str = Field(description="The plugin's id from its passport")
    name: str = Field(description="The plugin's name")
    title: str = Field(description="The plugin's title")
    description: str = Field(description="The plugin's description")
    private: bool = Field(description="Whether it is the organization's private plugin")
    withdrawn: bool = Field(description="Whether the marketplace withdrew it")
    version: str = Field(description="The version offered or installed")
    purl: str = Field(description="The version's source")
    sha256: str = Field(description="The wheel's SHA-256")
    core_version: str = Field(description="Active Maxitor version")
    tables_known: bool = Field(description="Whether the wheel could be read")
    core_range: str | None = Field(description="The core range of its passport")
    fits_core: bool = Field(description="Whether it fits this core")
    optional_dependencies: tuple[OptionalDependencySchema, ...] = Field(
        default=(), description="Optional connections in both directions"
    )
    extension_requirements: list[ExtensionRequirementSchema] = Field(
        description="Required extensions and their active releases"
    )
    dependencies: list[DependencySchema] = Field(description="The plugins it needs")
    sections: list[SectionSchema] = Field(description="The sections it adds to the tree")
    tables: list[str] = Field(description="The tables of its schema.yaml; empty when its wheel is not at hand")
    schema_name: str = Field(description="Its schema, built or to be built")
    database_user: str = Field(description="Its database user, built or to be built")
    deployed: bool = Field(description="Whether its schema exists already, so installing builds nothing")
    state: str | None = Field(description="Its state in the organization; empty when it is not installed")


@meta(
    description="The details of a plugin the organization can see: passport, wheel, tables, schema",
    domain=PluginsDomain,
)
@check_roles(AccountRole)
@connection(EventIntakeController, key=INTAKE, description="Optional event change inspection")
@depends(
    InspectPluginChangeAction, mode=UseCase.include, description="Project optional connections for visible releases"
)
@connection(PluginRegistryStorage, key=REGISTRY, description="The schema plugins")
@connection(PluginTokensController, key=PLUGIN_TOKENS_CONNECTION_KEY, description="Bind review to the selected plan")
@connection(WheelStorage, key=WHEELS_CONNECTION_KEY, description="The wheels Maxitor keeps, by SHA-256")
class PluginDetailsAction(BaseAction[PluginParams, DetailsResult]):
    """
    AI-CORE-BEGIN
    ROLE: Give the details panel its plugin.
    CONTRACT: Only an active administrator; 404 for a plugin the organization cannot see.
    AI-CORE-END
    """

    @access_decide("Let through only an active administrator of the organization")
    @context_requires(Ctx.User.user_id)
    async def administrator_access_decide(self, params: PluginParams, box: ToolsBox, connections: Connections, ctx: ContextView) -> Verdict:
        """The same refusal as for a made-up address."""
        _ = box
        return await administrator_verdict(connections, params.code, str(ctx.get(Ctx.User.user_id)))

    @result_instance("catalog", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("version_id", str, required=True)  # type: ignore[untyped-decorator]
    @result_instance("inspection", InspectResult, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Read the visible release and both directions of its connections under one lifecycle guard")
    @context_requires(Ctx.User.user_id, Ctx.User.session_id, "user.review_tab")
    async def snapshot_aspect(self, params: PluginParams, state: BaseState, box: ToolsBox, connections: Connections, ctx: ContextView) -> dict[str, Any]:
        _ = state
        store = registry(connections)
        async with store.transaction():
            await store.deployment_guard()
            identity = await administered(connections, params.code, str(ctx.get(Ctx.User.user_id)))
            await store.lifecycle_guard(identity["id"], exclusive=False)
            organization = await administered(connections, params.code, str(ctx.get(Ctx.User.user_id)))
            if identity["id"] != organization["id"]:
                raise OrganizationNotFoundError("not_found")
            found = await store.plugin_for(organization["id"], params.passport_id)
            if found is None:
                raise OrganizationNotFoundError("not_found")
            states = await store.live_states(organization["id"])
            requirements = await display_requirements(store, [found["version_id"]])
            needed = await store.dependencies([found["version_id"]])
            sections = await store.sections([found["version_id"]])
            schema_name = found["schema_name"] or schema_name_of(found["name"], found["version"])
            deployed = found.get("deployed_at") is not None or found["schema_name"] is not None
            if deployed and not found["schema_name"]:
                schema_name = ""
            extension = next(
                (item for item in requirements.get(found["version_id"], []) if item.extension == "events"), None
            )
            journal = found["passport_id"] == JOURNAL_ID
            inspection = await box.run(
                InspectPluginChangeAction,
                InspectParams(
                    organization=organization["id"],
                    target=found["version_id"],
                    offers=(found["version_id"],),
                    operation="grant" if journal else "catalog",
                ),
                {REGISTRY: store, INTAKE: connections[INTAKE], PLUGIN_TOKENS_CONNECTION_KEY: connections[PLUGIN_TOKENS_CONNECTION_KEY]},
            )
            access = None
            if extension:
                access = await event_preview(
                    store,
                    organization["id"],
                    found,
                    cast(PluginTokensController, connections[PLUGIN_TOKENS_CONNECTION_KEY]),
                    (
                        str(ctx.get(Ctx.User.user_id)),
                        str(ctx.get(Ctx.User.session_id)),
                        str(ctx.get("user.review_tab")),
                    ),
                    extension.installed_version,
                    review=inspection.review,
                    effects=inspection.effects,
                    event_effects=inspection.event_effects,
                )
            if access and access.generation and inspection.effects:
                removal = await box.run(
                    InspectPluginChangeAction,
                    InspectParams(organization=organization["id"], target=found["version_id"], operation="revoke"),
                    {REGISTRY: store, INTAKE: connections[INTAKE], PLUGIN_TOKENS_CONNECTION_KEY: connections[PLUGIN_TOKENS_CONNECTION_KEY]},
                )
                access = access.model_copy(update={"withdrawal": removal.effects})
            catalog = {
                "core_version": version("maxitor"),
                "tables_known": False,
                "optional_dependencies": inspection.optional.get(found["version_id"], ()),
                "event_access": access,
                "passport_id": found["passport_id"],
                "name": found["name"],
                "title": found["title"],
                "description": found["description"],
                "private": found["owner_organization_id"] is not None,
                "withdrawn": found["plugin_state"] == "withdrawn",
                "version": found["version"],
                "purl": found["purl"],
                "sha256": found["sha256"],
                "core_range": found["core_range"],
                "fits_core": fits_core(found["core_range"]),
                "extension_requirements": requirements.get(found["version_id"], []),
                "dependencies": [
                    DependencySchema(
                        passport_id=d["passport_id"], installed=states.get(d["passport_id"]) in ("enabled", "disabled")
                    )
                    for d in needed
                ],
                "sections": [SectionSchema(title=s["title"], path=s["path"]) for s in sections],
                "tables": [],
                "schema_name": schema_name,
                "database_user": found["database_user"] or (f"plg_{schema_name}" if schema_name else ""),
                "deployed": deployed,
                "state": found["row_state"],
            }
        return {"catalog": catalog, "version_id": found["version_id"], "inspection": inspection}

    @result_instance("details", DetailsResult, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Describe standalone pages and required plugin relationships from the same snapshot")
    async def profile_aspect(
        self, params: PluginParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, DetailsResult]:
        _ = box, connections
        inspection = cast(InspectResult, state["inspection"])
        version_id = cast(str, state["version_id"])
        release = next(item for item in inspection.releases if item.version_id == version_id)
        paths: dict[str, tuple[str, ...]] = {"root": ()}
        pages = []
        for node in release.nodes:
            if node.parent not in paths:
                continue
            label = node.title
            if not label and node.each_key:
                label = node.each_key.removesuffix("_id").replace("_", " ").capitalize()
            paths[node.full_name] = paths[node.parent] + ((label,) if label else ())
            if node.page and node.title:
                pages.append(PluginPageSchema(title=node.title, path=paths[node.parent], roles=node.roles))
        details = DetailsResult(
            reference_targets=release.references.targets,
            reference_uses=inspection.current_reference_uses,
            reference_installation=(
                release.installation if release.references.targets and release.state in ("enabled", "disabled") else None
            ),
            pages=tuple(pages),
            required_by=tuple(
                item.title
                for item in inspection.releases
                if item.state == "enabled"
                and any(not dep.provider_name and dep.passport_id == params.passport_id for dep in item.needs)
            ),
            required_versions={
                dep.passport_id: dep.version_range for dep in release.needs if not dep.provider_name
            },
            **cast(dict[str, Any], state["catalog"]),
        )
        return {"details": details}

    @summary_aspect("List schema tables from the exact wheel without executing package code or holding the guard")
    async def details_summary(self, params: PluginParams, state: BaseState, box: ToolsBox, connections: Connections) -> DetailsResult:
        _ = params, box
        details = cast(DetailsResult, state["details"])
        data = cast(WheelStorage, connections[WHEELS_CONNECTION_KEY]).read(details.sha256)
        if data is None:
            return details
        try:
            schema = read_wheel(data).plugin_schema()
        except (WheelRefusedError, PluginSchemaError):
            return details
        return details.model_copy(update={"tables_known": True, "tables": [table.name for table in schema.tables]})
