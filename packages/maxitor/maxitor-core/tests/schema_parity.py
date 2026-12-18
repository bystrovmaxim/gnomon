# packages/maxitor/maxitor-core/tests/schema_parity.py
"""Offline parity for a model's stored fields, including required associations."""

from datetime import datetime
from typing import get_args
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import Table


def assert_parity(
    model: type[BaseModel], table: Table, *, references: dict[str, str] | None = None, inverse: tuple[str, ...] = ()
) -> None:
    """Map model link names to stored foreign keys and explicitly omit inverse collections."""
    references = references or {}
    fields = {references.get(key, key): field for key, field in model.model_fields.items() if key not in inverse}
    for name in sorted(set(fields) ^ set(table.c.keys())):
        model_type = fields[name].annotation if name in fields else "missing"
        stored_type = table.c[name].type if name in table.c else "missing"
        raise AssertionError(f"{table.name}.{name} model={model_type}, snapshot={stored_type}")
    assert table.comment and list(table.primary_key.columns.keys()) == ["id"]
    for column in table.columns:
        field = fields[column.name]
        label = f"{table.name}.{column.name}"
        assert field.description and column.comment == field.description, f"{label} description"
        parts = get_args(field.annotation)
        nullable = type(None) in parts
        assert nullable == column.nullable, f"{label} model nullable={nullable}, snapshot nullable={column.nullable}"
        kind = (
            next((part for part in parts if part is not type(None)), field.annotation) if nullable else field.annotation
        )
        if column.name in references.values():
            assert column.foreign_keys, f"{label} reference"
            kind = str if column.name.endswith("_code") else UUID
        assert column.type.python_type == kind, f"{label} expected {kind}, found {column.type}"
        if kind is datetime:
            assert column.type.timezone, label


def assert_history(table: Table, history: Table) -> None:
    """The history preserves every stored field, including its nullability and time zone."""
    assert list(history.primary_key.columns.keys()) == ["id", "valid_from_at"]
    for field in table.columns:
        copy = history.c[field.name]
        assert copy.nullable == field.nullable and str(copy.type) == str(field.type)
        assert copy.comment and field.default is field.server_default is None
        if field.type.python_type is datetime:
            assert copy.type.timezone
    assert history.c.valid_during.computed and history.c.valid_during.computed.persisted
