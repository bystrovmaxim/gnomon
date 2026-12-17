"""Compare the plugins' schema snapshots with the installer's declarations."""

import runpy
from pathlib import Path

import pytest
from maxitor.core.plugins.ddl import build_statements
from maxitor_plugin_sdk.plugin_schema import read_plugin_schema, with_receipts
from sqlalchemy.dialects.postgresql import dialect


@pytest.mark.parametrize(
    ("package", "namespace", "name", "mechanics"),
    [
        ("template", "notes", "accepted_invitation_counts", True),
        ("event-log", "event_log", "event_log_entries", False),
    ],
)
def test_plugin_snapshot(package, namespace, name, mechanics):
    project = Path(__file__).resolve().parents[3] / ("maxitor-plugin-" + package)
    snapshot = runpy.run_path(str(project / "schema" / namespace / (name + ".py")))[name]
    declaration = read_plugin_schema(project / "src" / ("maxitor_" + namespace) / "schema.yaml")
    schema = with_receipts(declaration)
    table = schema.table(name)
    assert table.mechanics is mechanics
    assert snapshot.comment == table.description
    assert list(snapshot.primary_key.columns.keys()) == ["organization_id", "id"]
    assert list(snapshot.columns.keys()) == [
        "id",
        "organization_id",
        *(col.name for col in table.columns),
        "created_at",
        "updated_at",
    ]
    assert {tuple(i.columns.keys()) for i in snapshot.indexes} == {("organization_id", *cols) for cols in table.indexes}
    expected = {"uuid": "UUID", "text": "TEXT", "bigint": "BIGINT", "jsonb": "JSONB", "timestamptz": "TIMESTAMP WITH TIME ZONE"}
    for column in table.columns:
        model = snapshot.c[column.name]
        assert model.nullable == column.nullable and model.comment == column.description
        assert model.type.compile(dialect=dialect()) == expected[column.type]
    sql = "\n".join(build_statements(schema))
    for key in ("event_receipt_marks", "handled_events", name):
        assert f'CREATE TABLE "{key}"' in sql
    assert (f'CREATE TABLE "{name}_versions"' in sql) is not mechanics
    assert not list((project / "src").rglob("*.sql"))
