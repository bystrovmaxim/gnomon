# packages/maxitor/maxitor-core/tests/test_plugins_ddl.py
"""
The statements built from a schema.yaml keep versioned storage by construction: every table has its version table,
the service fields, the overlap constraint and a key that begins with the organization; a table of mechanics has no
versions; every name is quoted and every description a literal.
"""

from __future__ import annotations

import re
from dataclasses import replace
from uuid import uuid4

import pytest
from maxitor.core.datamodel.plugins.removal_table_core_entity import RemovalTableCoreEntity
from maxitor.core.plugins.actions.plan_removal_batches_action import (
    PlanRemovalBatchesAction,
    PlanRemovalBatchesParams,
    PlanRemovalBatchesResult,
)
from maxitor.core.plugins.ddl import build_statements, literal
from maxitor.plugin_installer.loop import INSTALLER
from maxitor_plugin_sdk.events.machine import EventMachine
from maxitor_plugin_sdk.plugin_schema import (
    Key,
    PluginSchema,
    parse_plugin_schema,
    reference_permissions,
    with_receipts,
)

SCHEMA = """
schema: 1
tables:
  note:
    description: A note's text — "quoted" and it's fine.
    columns:
      item_id: {type: uuid, nullable: false, description: The item the note is about.}
      body: {type: text, nullable: true, description: The text; NULL while a draft.}
    indexes: [[item_id]]
  note_tag:
    description: A tag of a note.
    columns:
      note_id: {type: uuid, nullable: false, description: The note.}
      tag: {type: text, nullable: false, description: The tag.}
    unique: [[note_id, tag]]
    keys:
      - {columns: [note_id], table: note, references: [id]}
mechanics:
  import_ledger:
    description: What was imported.
    columns:
      source: {type: text, nullable: false, description: The source.}
"""


@pytest.fixture(scope="module")
def statements() -> list[str]:
    return build_statements(parse_plugin_schema(SCHEMA))


def _create(statements: list[str], table: str) -> str:
    return next(s for s in statements if s.startswith(f'CREATE TABLE "{table}" ('))


def test_every_declared_table_has_its_version_table(statements: list[str]) -> None:
    created = re.findall(r'^CREATE TABLE "(\w+)"', "\n".join(statements), re.M)
    assert created == ["note", "note_versions", "note_tag", "note_tag_versions", "import_ledger"]


def test_the_service_fields_and_the_organizations_key(statements: list[str]) -> None:
    note = _create(statements, "note")
    for line in ('"id" uuid NOT NULL', '"organization_id" uuid NOT NULL', '"body" text NULL', '"created_at" timestamptz NOT NULL', '"updated_at" timestamptz NULL'):
        assert line in note
    assert 'CONSTRAINT "note_pk" PRIMARY KEY ("organization_id", "id")' in note
    versions = _create(statements, "note_versions")
    assert 'CONSTRAINT "note_versions_pk" PRIMARY KEY ("organization_id", "id", "valid_from_at")' in versions
    assert 'EXCLUDE USING gist ("organization_id" WITH =, "id" WITH =, valid_during WITH &&)' in versions
    for line in ('"valid_to_at" timestamptz NULL', '"author_id" uuid NULL', '"operation" text NOT NULL', '"closed_by" uuid NULL', '"closed_operation" text NULL', '"item_id" uuid NOT NULL'):
        assert line in versions
    assert 'CREATE INDEX "note_versions_open" ON "note_versions" ("organization_id", "id") WHERE valid_to_at IS NULL' in statements


def test_every_table_is_found_by_its_organization_first(statements: list[str]) -> None:
    for table in ("note", "note_versions", "note_tag", "note_tag_versions", "import_ledger"):
        assert re.search(r'PRIMARY KEY \("organization_id"', _create(statements, table)), table
    assert 'CREATE INDEX "note_i1" ON "note" ("organization_id", "item_id")' in statements
    assert 'CONSTRAINT "note_tag_u1" UNIQUE ("organization_id", "note_id", "tag")' in _create(statements, "note_tag")


def test_a_table_of_mechanics_has_no_versions(statements: list[str]) -> None:
    assert not any("import_ledger_versions" in s for s in statements)
    assert 'CONSTRAINT "import_ledger_pk" PRIMARY KEY ("organization_id", "id")' in _create(statements, "import_ledger")


def test_keys_come_after_every_table_and_never_cascade(statements: list[str]) -> None:
    key = statements[-1]
    assert key == (
        'ALTER TABLE "note_tag" ADD CONSTRAINT "note_tag_k1" FOREIGN KEY ("organization_id", "note_id")'
        ' REFERENCES "note" ("organization_id", "id") ON DELETE RESTRICT ON UPDATE RESTRICT'
    )
    assert all("CASCADE" not in s and " DEFAULT " not in s for s in statements)


def test_every_table_and_column_is_described(statements: list[str]) -> None:
    text = "\n".join(statements)
    for table in ("note", "note_versions", "note_tag", "note_tag_versions", "import_ledger"):
        assert f'COMMENT ON TABLE "{table}" IS' in text
        for column in re.findall(r'^\s+"(\w+)" ', _create(statements, table), re.M):
            assert f'COMMENT ON COLUMN "{table}"."{column}" IS' in text, f"{table}.{column}"
    assert "COMMENT ON TABLE \"note\" IS 'A note''s text — \"quoted\" and it''s fine.'" in text


def test_no_statement_names_a_schema(statements: list[str]) -> None:
    for statement in statements:
        code = re.sub(r"'(?:[^']|'')*'", "''", statement)
        assert not re.search(r'"\w+"\."\w+" (?!IS)', code.replace("COMMENT ON COLUMN", "")), statement


def test_a_literal_doubles_quotes_and_refuses_nul() -> None:
    assert literal("it's") == "'it''s'"
    with pytest.raises(ValueError):
        literal("a\x00b")

def test_time_scale_indexes_cover_only_version_tables(statements):
    indexes=[s for s in statements if s.startswith("CREATE INDEX") and "_versions_from" in s]
    for table in ("note","note_tag"):
        name=f'"{table}_versions_from"'
        assert f'CREATE INDEX {name} ON "{table}_versions" ("organization_id", "valid_from_at")' in indexes
        assert any(s.startswith(f"COMMENT ON INDEX {name} IS '") for s in statements)
        assert any(f'INDEX "{table}_versions_open"' in s and "WHERE valid_to_at IS NULL" in s for s in statements)
    assert len(indexes)==2


DRAFT = """
  note_change:
    description: A person's draft.
    primary_key: [person_id, note_id]
    columns:
      person_id: {type: uuid, nullable: false, description: Author.}
      note_id: {type: uuid, nullable: false, description: Original note.}
      body: {type: text, nullable: true, description: Work in progress.}
    indexes: [[note_id]]
    keys:
      - {columns: [note_id], table: note, references: [id]}
"""
RELEASE = uuid4()
NAMESPACE = "sample_1_0_0"


@pytest.fixture(scope="module")
def declaration() -> PluginSchema:
    business = parse_plugin_schema(SCHEMA.replace("mechanics:", DRAFT + "mechanics:"))
    return replace(with_receipts(business), reference_roles=("owner", "consumer"))


def _catalog(declaration: PluginSchema) -> dict[str, RemovalTableCoreEntity]:
    """Read the actual CREATE and ALTER statements independently of the inventory planner."""
    statements = [s.replace('"', "").replace("TIMESTAMP WITH TIME ZONE", "timestamptz") for s in build_statements(declaration)]
    aliases = {"bigint": "int8", "integer": "int4", "boolean": "bool"}
    grants = {name: (insert, updates) for name, insert, updates in reference_permissions(declaration.reference_roles)}
    edges = re.findall(
        r"ALTER TABLE (\w+) ADD CONSTRAINT \w+ FOREIGN KEY *\(([^)]+)\) REFERENCES (\w+) \(([^)]+)\)",
        "\n".join(statements),
    )
    layout = {}
    for sql in statements:
        if not sql.startswith("CREATE TABLE "):
            continue
        name = sql.split()[2]
        columns = re.findall(r"^\s+([a-z]\w*) (\w+)", sql, re.M)
        primary = re.search(r"PRIMARY KEY \(([^)]+)\)", sql)
        assert primary
        insert, updates = grants.get(name, (False, ()))
        rights = ("INSERT", "SELECT") if insert else ("SELECT",)
        foreign = tuple(sorted(
            f"{local}->{target}:{remote}".replace(" ", "") for child, local, target, remote in edges if child == name
        ))
        layout[name] = RemovalTableCoreEntity(
            id=name, namespace=NAMESPACE, columns=tuple(column for column, _ in columns),
            kinds=tuple(aliases.get(kind.lower(), kind.lower()) for _, kind in columns),
            primary_key=tuple(primary[1].split(", ")), indexed=True, owned=True, restricted=True,
            foreign_keys=foreign, parents=tuple(sorted({target for child, _, target, _ in edges if child == name})),
            foreign_access=True, update_columns=tuple(sorted(updates)), definition=(sql,),
            rights=rights if name in grants else ("DELETE", "INSERT", "SELECT", "UPDATE"),
        )
    return layout


@pytest.fixture(scope="module")
def plan():
    machine = EventMachine().machine

    async def inspect(declaration: PluginSchema, *layout: RemovalTableCoreEntity) -> PlanRemovalBatchesResult:
        return await machine.run(
            INSTALLER, PlanRemovalBatchesAction(),
            PlanRemovalBatchesParams(
                release=RELEASE, namespace=NAMESPACE, login=f"plg_{NAMESPACE}", declaration=declaration, layout=layout,
            ), {},
        )

    return inspect


@pytest.mark.parametrize("roles", [(), ("owner",), ("consumer",), ("owner", "consumer")])
async def test_removal_covers_the_deployed_scoped_tables_once_in_dependency_order(plan, declaration, roles):
    schema = replace(declaration, reference_roles=roles)
    layout = _catalog(schema)
    result = await plan(schema, *layout.values())
    assert result.valid and result.digest
    ordered = result.tables
    scoped = {name for name, row in layout.items() if "organization_id" in row.columns}
    assert set(ordered) == scoped and len(ordered) == len(scoped)
    assert {"import_ledger", "handled_events", "event_receipt_marks"} <= scoped
    assert layout["note_change_versions"].primary_key == ("organization_id", "person_id", "note_id", "valid_from_at")
    for name in ("note", "note_tag", "note_change"):
        assert ordered.index(f"{name}_versions") + 1 == ordered.index(name)
    for child in ordered:
        for parent in scoped.intersection(layout[child].parents):
            assert ordered.index(child) < ordered.index(parent)
    if roles:
        assert ordered[-1] == "reference_admissions"
        assert "reference_admission_states" in layout and "reference_admission_states" not in ordered
    assert ("reference_targets" in scoped) == ("owner" in roles)
    assert ("reference_operations" in scoped) == ("consumer" in roles)


async def test_removal_inventory_is_independent_of_catalog_order(plan, declaration):
    layout = _catalog(declaration)
    original = await plan(declaration, *layout.values())
    assert original.valid
    operations = layout["reference_operations"]
    layout[operations.id] = operations.model_copy(update={"foreign_keys": tuple(reversed(operations.foreign_keys))})
    assert await plan(declaration, *reversed(layout.values())) == original
    layout[operations.id] = operations.model_copy(update={"definition": ("changed",)})
    assert (await plan(declaration, *layout.values())).digest != original.digest


@pytest.mark.parametrize(("table", "change"), [
    ("note", {"namespace": "sample_2_0_0"}),
    ("note_change_versions", {"indexed": False}),
    ("note_change", {"primary_key": ("organization_id", "note_id", "person_id")}),
    ("note", {"foreign_access": False}),
    ("note_tag", {"foreign_keys": ("organization_id,id->note:organization_id,id",)}),
    ("note_tag", {"foreign_keys": ("organization_id,note_id->note:id,organization_id",)}),
    ("reference_operations", {"foreign_keys": ()}),
    ("reference_sources", {"update_columns": ()}),
    ("reference_admission_states", {"rights": ("DELETE", "SELECT")}),
    ("handled_events", {"columns": ("organization_id", "id")}),
    ("event_receipt_marks", {"kinds": ("uuid", "uuid", "int4", "timestamptz", "timestamptz")}),
    ("note_versions", None),
], ids=["namespace", "index", "draft-key", "lookup", "local-key", "remote-key", "sdk-keys",
        "update", "dictionary", "receipt", "mark", "missing"])
async def test_removal_refuses_drift_in_any_deployed_relation(plan, declaration, table, change):
    layout = _catalog(declaration)
    row = layout.pop(table)
    if change:
        layout[table] = row.model_copy(update=change)
    assert await plan(declaration, *layout.values()) == PlanRemovalBatchesResult(valid=False)


@pytest.mark.parametrize("problem", ["duplicate", "extra", "ambiguous", "cycle"])
async def test_removal_refuses_unrecognized_or_unorderable_layouts(plan, declaration, problem):
    note, *others = declaration.tables
    if problem == "cycle":
        note = replace(note, keys=(Key(("item_id",), "note_tag", ("id",)),))
        declaration = replace(declaration, tables=(note, *others))
    layout = _catalog(declaration)
    if problem == "duplicate":
        layout["copy"] = layout["note"]
    elif problem == "extra":
        layout["copy"] = layout["note"].model_copy(update={"id": "copy"})
    elif problem == "ambiguous":
        declaration = replace(declaration, tables=(*declaration.tables, note))
    assert await plan(declaration, *layout.values()) == PlanRemovalBatchesResult(valid=False)


async def test_verified_empty_release_has_a_digest_and_no_work(plan):
    result = await plan(PluginSchema())
    assert result.valid and result.digest and not result.tables
