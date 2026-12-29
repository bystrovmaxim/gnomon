"""Only a complete reviewed layout can supply a removal plan."""

from collections.abc import Iterable
from dataclasses import replace
from typing import Any
from uuid import uuid4

import pytest
from maxitor.core.datamodel.plugins.removal_table_core_entity import RemovalTableCoreEntity
from maxitor.core.plugins.actions.plan_removal_batches_action import (
    PlanRemovalBatchesAction,
    PlanRemovalBatchesParams,
    PlanRemovalBatchesResult,
)
from maxitor.plugin_installer.loop import INSTALLER
from maxitor_plugin_sdk.events.machine import EventMachine
from maxitor_plugin_sdk.plugin_schema import Column, Key, PluginSchema, Table

from .removal_test_tables import physical

ITEMS = Table("items", "Items", (Column("name", "text", False, "Item name"),), ("id",))
USES = Table(
    "uses", "Uses", (Column("item_id", "uuid", False, "Item"),), ("id",),
    keys=(Key(("item_id",), "items", ("id",)),), mechanics=True,
)
RELEASE = uuid4()


async def plan(
    tables: Iterable[RemovalTableCoreEntity], contract: PluginSchema = PluginSchema(tables=(ITEMS, USES)),
) -> PlanRemovalBatchesResult:
    return await EventMachine().machine.run(
        INSTALLER, PlanRemovalBatchesAction(),
        PlanRemovalBatchesParams(release=RELEASE, namespace="sample_1_0_0", login="plg_sample_1_0_0",
                                 declaration=contract, layout=tuple(tables)), {},
    )


async def test_history_and_children_come_first_and_inventory_order_is_stable():
    tables = [physical("items"), physical("items_versions"), physical("uses", parents=("items",))]
    result = await plan(tables)
    assert result.valid
    assert result.tables == ("uses", "items_versions", "items")
    assert result == await plan(reversed(tables))
    changed = tables[0].model_copy(update={"definition": ("changed",)})
    assert (await plan([changed, *tables[1:]])).digest != result.digest


@pytest.mark.parametrize("fault", ["absent", "extra", "index", "foreign", "owner", "rights", "key", "columns", "incoming", "cycle", "type"])
async def test_incomplete_or_unsafe_physical_evidence_refuses_every_table(fault):
    tables = [physical("items"), physical("items_versions"), physical("uses", parents=("items",))]
    contract = PluginSchema(tables=(ITEMS, USES))
    if fault == "absent":
        tables.pop(1)
    elif fault == "extra":
        tables.append(physical("staging"))
    elif fault == "cycle":
        contract = PluginSchema(tables=(replace(ITEMS, keys=(Key(("id",), "uses", ("id",)),)), USES))
        tables[0] = physical("items", parents=("uses",))
    else:
        changes: dict[str, dict[str, Any]] = {
            "type": {"kinds": ("text", *tables[0].kinds[1:])},
            "index": {"indexed": False}, "foreign": {"foreign_access": False},
            "owner": {"owned": False}, "rights": {"rights": ("SELECT",)},
            "key": {"primary_key": ("id",)}, "columns": {"columns": ("id",)},
            "incoming": {"restricted": False},
        }
        tables[0] = tables[0].model_copy(update=changes[fault])
    result = await plan(tables, contract)
    assert not result.valid and not result.tables and not result.digest


@pytest.mark.parametrize("fault", ["type", "parent", "dictionary_key"])
async def test_sdk_inventory_must_match_the_reviewed_types_and_keys(fault):
    from maxitor_plugin_sdk.plugin_schema import reference_inventory, reference_permissions

    roles = ("owner", "consumer")
    contract = PluginSchema(tables=(ITEMS,), reference_roles=roles)
    permissions = {key: (insert, grants) for key, insert, grants in reference_permissions(roles)}
    tables = [physical("items"), physical("items_versions")]
    for item in reference_inventory(roles):
        insert, grants = permissions[item.name]
        tables.append(RemovalTableCoreEntity(
            id=item.name, namespace="sample_1_0_0", columns=item.columns, kinds=item.kinds,
            update_columns=tuple(sorted(grants)), foreign_keys=item.foreign_keys,
            primary_key=item.primary_key, parents=item.parents, indexed=True, owned=True, restricted=True,
            rights=("INSERT", "SELECT") if insert else ("SELECT",), definition=("fixture",), foreign_access=True,
        ))
    original = await plan(tables, contract)
    assert original.valid and original.tables[-1] == "reference_admissions"
    assert "reference_admission_states" not in original.tables
    target = "reference_admission_states" if fault == "dictionary_key" else "reference_admissions"
    for index, row in enumerate(tables):
        if row.id == target:
            changes: dict[str, dict[str, Any]] = {
                "type": {"kinds": ("text", *row.kinds[1:])},
                "parent": {"parents": ()},
                "dictionary_key": {"primary_key": ("created_at",)},
            }
            tables[index] = row.model_copy(update=changes[fault])
    result = await plan(tables, contract)
    assert not result.valid and not result.tables and not result.digest
