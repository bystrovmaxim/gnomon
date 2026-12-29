"""Check the owner and consumer storage models against their respective SQL snapshots."""

import re
from importlib import import_module
from typing import get_args
from uuid import UUID, uuid4

import pytest
from maxitor_plugin_sdk import plugin_schema as schemas
from maxitor_plugin_sdk.installation_selection_core_entity import InstallationSelectionCoreEntity

from aoa.action_machine.domain.exceptions import FieldNotLoadedError


def assert_models(entities, bindings):
    actual = {entity.__name__: entity for entity in entities if entity.__name__.endswith("CoreEntity")}
    # The selection is a read of a core function outside the plugin's physical reference tables.
    assert actual.pop("InstallationSelectionCoreEntity") is InstallationSelectionCoreEntity
    fields = InstallationSelectionCoreEntity.model_fields
    assert tuple(fields) == ("organization_id", "id", "release_id", "state", "enabled_since")
    assert all(field.description and field.is_required() for field in fields.values())
    with pytest.raises(FieldNotLoadedError):
        _ = InstallationSelectionCoreEntity.partial(id=uuid4()).enabled_since
    assert actual.keys() == bindings.keys()
    for name, (table, aliases, inverse) in bindings.items():
        snapshot = import_module(f"maxitor_plugin_sdk.schema.references.{table}")
        assert_model(getattr(snapshot, table), actual[name], aliases, inverse)


def assert_seeds(codes):
    tables = {row["name"]: row for row in schemas._reference_manifest()}
    for name, entity in codes.items():
        actual = set(re.findall(r"\('([a-z_-]+)', false,", tables[name]["seed"]))
        assert actual == set(entity.codes()), name


def assert_column(column, field, is_reference):
    label = column.table.name + "." + column.name
    assert field.description and column.comment, label
    types = get_args(field.annotation)
    assert column.nullable == (type(None) in types), label
    actual = next(arg for arg in types if arg is not type(None)) if column.nullable else field.annotation
    if is_reference:
        assert column.foreign_keys, label
        actual = UUID if column.name.endswith("_id") else str
    assert column.type.python_type is actual, label


def assert_model(table, entity, aliases, inverse):
    fields = {aliases.get(name, name): value for name, value in entity.model_fields.items() if name not in inverse}
    assert set(fields) == set(table.c.keys()), table.name
    assert table.primary_key.columns.keys() == ["organization_id", "id"]
    assert list(table.c.keys())[:2] == ["id", "organization_id"]
    assert list(table.c.keys())[-2:] == ["created_at", "updated_at"]
    partially_loaded = entity.partial(id=uuid4())
    with pytest.raises(FieldNotLoadedError):
        _ = partially_loaded.organization_id
    for column in table.c:
        assert_column(column, fields[column.name], column.name in aliases.values())
    for index in table.indexes:
        assert index.columns.keys()[0] == "organization_id" and index.info["description"]
    for constraint in table.foreign_key_constraints:
        assert constraint.ondelete == constraint.onupdate == "NO ACTION"
        if constraint.elements[0].target_fullname.endswith((".id", ".organization_id")):
            assert constraint.columns.keys()[0] == "organization_id"
