"""Validate the entire physical release before ordering any table for cleanup."""

import hashlib
import json
from typing import Any, cast
from uuid import UUID

from maxitor.core.datamodel.plugins.removal_table_core_entity import RemovalTableCoreEntity
from maxitor.core.plugins.installer_role import InstallerRole
from maxitor.core.plugins.plugins_domain import PluginsDomain
from maxitor_plugin_sdk.plugin_schema import PluginSchema, reference_inventory, reference_permissions
from pydantic import Field

from aoa.action_machine.intents.aspects import regular_aspect, summary_aspect
from aoa.action_machine.intents.check_roles import check_roles
from aoa.action_machine.intents.checkers import result_instance
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox


class PlanRemovalBatchesParams(BaseParams):
    release: UUID = Field(description="Reviewed release identity")
    namespace: str = Field(description="Verified schema of the deployment")
    login: str = Field(description="Verified database role of the deployment")
    declaration: PluginSchema = Field(description="Reviewed wheel schema with the SDK's injected tables")
    layout: tuple[RemovalTableCoreEntity, ...] = Field(description="Complete observed relations in this schema")


class PlanRemovalBatchesResult(BaseResult):
    valid: bool = Field(description="Whether the complete release is supported")
    tables: tuple[str, ...] = Field(default=(), description="Ordered organization-scoped tables")
    digest: str = Field(default="", description="Canonical release layout digest for a supported release")


@meta(description="Check release storage and plan bounded cleanup in dependency order", domain=PluginsDomain)
@check_roles(InstallerRole)
class PlanRemovalBatchesAction(BaseAction[PlanRemovalBatchesParams, PlanRemovalBatchesResult]):
    """Every relation must be known, including shared dictionaries that must survive."""

    @result_instance("distinct", bool, required=True)  # type: ignore[untyped-decorator]
    @result_instance("types", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("expected", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("history", dict, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Expand the reviewed business, history and SDK declarations")
    async def declaration_aspect(
        self, params: PlanRemovalBatchesParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        _ = state, box, connections
        expected: dict[str, tuple[tuple[str, ...], ...]] = {}
        history = {}
        types: dict[str, tuple[str, ...]] = {}
        aliases = {"integer": "int4", "bigint": "int8", "boolean": "bool"}
        writable = ("DELETE", "INSERT", "SELECT", "UPDATE")
        for table in params.declaration.tables:
            names = ("id", *(c.name for c in table.columns))
            fields = (*names[:1], "organization_id", *names[1:], "created_at", "updated_at")
            kinds = {
                "id": "uuid", "organization_id": "uuid", "created_at": "timestamptz", "updated_at": "timestamptz",
                **{c.name: aliases.get(c.type, c.type) for c in table.columns},
            }
            types[table.name] = tuple(kinds[column] for column in fields)
            key = ("organization_id", *table.primary_key)
            foreign = tuple(sorted(
                f"organization_id,{','.join(k.columns)}->{k.table}:organization_id,{','.join(k.references)}"
                for k in table.keys
            ))
            expected[table.name] = (fields, key, writable, tuple(sorted({k.table for k in table.keys})), foreign)
            if not table.mechanics:
                name = table.name + "_versions"
                history[table.name] = name
                fields = (*key, "valid_from_at", "valid_to_at", "valid_during", "author_id", "operation",
                          "closed_by", "closed_operation", *(c for c in names if c not in key), "created_at", "updated_at")
                kinds.update(
                    valid_from_at="timestamptz", valid_to_at="timestamptz", valid_during="tstzrange",
                    author_id="uuid", operation="text", closed_by="uuid", closed_operation="text",
                )
                types[name] = tuple(kinds[column] for column in fields)
                expected[name] = (fields, (*key, "valid_from_at"), writable, (), ())
        roles = params.declaration.reference_roles
        inserts = {name for name, insert, _ in reference_permissions(roles) if insert}
        inventory = reference_inventory(roles)
        for shape in inventory:
            rights = ("INSERT", "SELECT") if shape.name in inserts else ("SELECT",)
            expected[shape.name] = (shape.columns, shape.primary_key, rights, shape.parents, shape.foreign_keys)
            types[shape.name] = shape.kinds
        distinct = len(expected) == len(params.declaration.tables) + len(history) + len(inventory)
        return {"expected": expected, "types": types, "history": history, "distinct": distinct}

    @result_instance("history", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("layout", dict, required=True)  # type: ignore[untyped-decorator]
    @result_instance("verified", bool, required=True)  # type: ignore[untyped-decorator]
    @result_instance("scoped", set, required=True)  # type: ignore[untyped-decorator]
    @regular_aspect("Compare exact columns, primary keys, grants and dependency access paths")
    async def catalog_aspect(
        self, params: PlanRemovalBatchesParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> dict[str, Any]:
        _ = box, connections
        expected = cast(dict[str, Any], state["expected"])
        types = cast(dict[str, tuple[str, ...]], state["types"])
        updates = {name: tuple(sorted(grants)) for name, _, grants in reference_permissions(params.declaration.reference_roles)}
        scoped = {name for name, (columns, *_) in expected.items() if "organization_id" in columns}
        layout = {
            item.id: item.model_copy(update={
                "foreign_keys": tuple(sorted(item.foreign_keys)), "parents": tuple(sorted(item.parents)),
                "update_columns": tuple(sorted(item.update_columns)),
            })
            for item in params.layout
        }
        verified = bool(state["distinct"]) and len(layout) == len(params.layout) and layout.keys() == expected.keys()
        for item in layout.values():
            if item.id not in expected:
                continue
            columns, key, rights, parents, foreign = expected[item.id]
            identity = (item.namespace, item.columns, item.kinds, item.primary_key)
            permissions = (item.rights, item.update_columns)
            accessible = item.owned and item.restricted and item.indexed
            usable = item.foreign_access if item.id in scoped else scoped.isdisjoint(item.parents)
            dependencies = item.parents == parents and item.foreign_keys == foreign and set(parents).issubset(layout)
            if (
                identity != (params.namespace, columns, types[item.id], key)
                or permissions != (rights, updates.get(item.id, ()))
                or not accessible or not usable or not dependencies
            ):
                verified = False
        return {"verified": verified, "scoped": scoped, "layout": layout, "history": state["history"]}

    @summary_aspect("Order children before parents and freeze the verified layout independently of row counts")
    async def order_summary(
        self, params: PlanRemovalBatchesParams, state: BaseState, box: ToolsBox, connections: Connections
    ) -> PlanRemovalBatchesResult:
        _ = box, connections
        if not state["verified"]:
            return PlanRemovalBatchesResult(valid=False)
        history = cast(dict[str, str], state["history"])
        scoped = cast(set[str], state["scoped"])
        layout = cast(dict[str, RemovalTableCoreEntity], state["layout"])
        remaining = set(scoped)
        ordered = []
        while remaining:
            parents = {parent for child in remaining for parent in layout[child].parents}
            ready = remaining - parents
            if len(remaining) > 1:
                ready.discard("reference_admissions")
            if not ready:
                return PlanRemovalBatchesResult(valid=False)
            candidates = ready - set(history.values())
            name = min(candidates or ready)
            if name in history and history[name] in ready:
                ordered.append(history[name])
                remaining.remove(history[name])
            ordered.append(name)
            remaining.remove(name)
        canonical = json.dumps(
            [str(params.release), params.namespace, params.login,
             [layout[name].model_dump(mode="json") for name in sorted(layout)]],
            sort_keys=True, separators=(",", ":"),
        )
        return PlanRemovalBatchesResult(
            valid=True, tables=tuple(ordered), digest=hashlib.sha256(canonical.encode()).hexdigest(),
        )
