"""Trusted deployment statements and the roles selected by the reviewed passport."""

import json
from pathlib import Path

import pytest
from maxitor_plugin_sdk import plugin_schema as schemas

DOCUMENT = """schema: 1
tables:
  entries:
    description: A private business record.
    columns:
      title: {type: text, nullable: false, description: The visible title.}
"""
TARGETS = {"version": 1, "targets": ["item"]}


def test_installer_manifest_matches_every_snapshot():
    from maxitor_plugin_sdk.schema.build import compile_manifest

    manifest = compile_manifest()
    assert json.loads((Path(schemas.__file__).parent / "schema" / "reference-manifest.json").read_bytes()) == manifest
    assert len({row["name"] for row in manifest}) == len(manifest)
    for row in manifest:
        assert row["create"].startswith(f'CREATE TABLE {row["name"]} (')
        assert "DEFAULT" not in row["create"] and "CASCADE" not in row["create"]
        assert row["columns"][-2:] == ["created_at", "updated_at"]
        assert row["columns"][0] in ("id", "state", "code")
        if row["columns"][0] != "id":
            assert "is_obsolete" in row["columns"] and row["seed"]
        else:
            assert "PRIMARY KEY (organization_id, id)" in row["create"]
        for statement in row["keys"]:
            if "FOREIGN KEY" in statement:
                assert "ON DELETE NO ACTION ON UPDATE NO ACTION" in statement


def test_owner_and_receipts_are_independent_and_legacy_is_unchanged():
    source = schemas.parse_plugin_schema(DOCUMENT)
    combined = schemas.with_receipts(schemas.with_references(source, TARGETS))
    assert combined == schemas.with_references(schemas.with_receipts(source), TARGETS)
    assert combined.reference_roles == ("owner",)
    assert schemas.with_references(source, None) == source
    assert not schemas.reference_statements(())
    statements = schemas.reference_statements(combined.reference_roles)
    sql = "\n".join(statements)
    assert sql.count("CREATE TABLE reference_admissions (") == 1
    assert "CREATE TABLE reference_targets (" in sql
    assert "CREATE TABLE reference_sources (" not in sql
    assert "WHERE closed_at IS NULL" in sql
    assert "FOREIGN KEY(organization_id, reference_target_id)" in sql
    assert "UNIQUE (organization_id, consumer_organization_plugin_id, reference_attachment_id)" in sql
    assert max(i for i, s in enumerate(statements) if s.startswith("CREATE TABLE")) < min(
        i for i, s in enumerate(statements) if s.startswith("ALTER TABLE")
    )


@pytest.mark.parametrize("name", ["reference_targets", "reference_admission_states", "protected_references",
                                   "reference_targets_live", "reference_targets_pk", "reference_outcome_codes"])
def test_reserved_table_and_index_names_cannot_be_supplied_by_the_plugin(name):
    schema = schemas.parse_plugin_schema(DOCUMENT.replace("entries:", f"{name}:"))
    with pytest.raises(schemas.PluginSchemaError, match=name):
        schemas.with_references(schema, TARGETS)


def test_the_read_only_and_append_only_grants_have_no_write_backdoor():
    permissions = {table: (insert, update) for table, insert, update in schemas.reference_permissions(("owner",))}
    assert permissions["reference_admissions"] == (False, ())
    assert permissions["protected_reference_states"] == (False, ())
    assert permissions["reference_targets"] == (True, ("closed_at", "updated_at"))
    assert permissions["protected_references"] == (True, ("protected_reference_state", "updated_at"))
    assert permissions["reference_decisions"] == permissions["reference_repair_attempts"] == (True, ())
    with pytest.raises(schemas.PluginSchemaError):
        schemas.reference_statements(("foreign",))


def assert_model(table, entity, aliases, inverse=()):
    from typing import get_args
    from uuid import UUID, uuid4

    from aoa.action_machine.domain.exceptions import FieldNotLoadedError

    fields = {aliases.get(name, name): value for name, value in entity.model_fields.items() if name not in inverse}
    assert set(fields) == set(table.c.keys()), table.name
    assert table.primary_key.columns.keys() == ["organization_id", "id"]
    assert list(table.c.keys())[:2] == ["id", "organization_id"]
    assert list(table.c.keys())[-2:] == ["created_at", "updated_at"]
    partially_loaded = entity.partial(id=uuid4())
    with pytest.raises(FieldNotLoadedError):
        _ = partially_loaded.organization_id
    for column in table.c:
        field = fields[column.name]
        label = table.name + "." + column.name
        assert field.description and column.comment, label
        types = get_args(field.annotation)
        assert column.nullable == (type(None) in types), label
        actual = next((arg for arg in types if arg is not type(None)), field.annotation) if column.nullable else field.annotation
        if column.name in aliases.values():
            assert column.foreign_keys, label
            actual = UUID if column.name.endswith("_id") else str
        assert column.type.python_type is actual, label
    for index in table.indexes:
        assert index.columns.keys()[0] == "organization_id" and index.info["description"]
    for constraint in table.foreign_key_constraints:
        assert constraint.ondelete == constraint.onupdate == "NO ACTION"
        if constraint.elements[0].target_fullname.endswith((".id", ".organization_id")):
            assert constraint.columns.keys()[0] == "organization_id"


def test_owner_models_have_one_storage_mapping_and_real_inverse_links():
    from importlib import import_module

    from maxitor_plugin_sdk.references.storage.reference_owner_storage_wrapper import OWNER_ENTITIES

    mappings = {
        "ReferenceAdmissionCoreEntity": ("reference_admissions", {"state": "reference_admission_state"}, ()),
        "ReferenceTargetCoreEntity": ("reference_targets", {}, ("protected_references",)),
        "ProtectedReferenceCoreEntity": ("protected_references", {
            "reference_target": "reference_target_id", "state": "protected_reference_state",
        }, ()),
        "ReferenceDecisionCoreEntity": ("reference_decisions", {
            "reference_step": "reference_step_code", "reference_outcome": "reference_outcome_code",
        }, ()),
        "ReferenceRepairAttemptCoreEntity": ("reference_repair_attempts", {
            "reference_reason": "reference_reason_code", "reference_outcome": "reference_outcome_code",
        }, ()),
    }
    actual = {entity.__name__: entity for entity in OWNER_ENTITIES if entity.__name__.endswith("CoreEntity")}
    assert actual.keys() == mappings.keys()
    for name, (table, columns, inverse) in mappings.items():
        snapshot = import_module(f"maxitor_plugin_sdk.schema.references.{table}")
        assert_model(getattr(snapshot, table), actual[name], columns, inverse)


def test_owner_dictionary_codes_match_current_lifecycles_and_seeds():
    import re

    from maxitor_plugin_sdk.references.model.protected_reference_core_entity import ProtectedReferenceStateEntity
    from maxitor_plugin_sdk.references.model.reference_admission_core_entity import ReferenceAdmissionStateEntity
    from maxitor_plugin_sdk.references.model.reference_outcome_enum_entity import ReferenceOutcomeEnumEntity
    from maxitor_plugin_sdk.references.model.reference_reason_enum_entity import ReferenceReasonEnumEntity
    from maxitor_plugin_sdk.references.model.reference_step_enum_entity import ReferenceStepEnumEntity

    tables = {row["name"]: row for row in schemas._reference_manifest()}
    for table, entity in (
        ("reference_admission_states", ReferenceAdmissionStateEntity),
        ("protected_reference_states", ProtectedReferenceStateEntity),
        ("reference_outcome_codes", ReferenceOutcomeEnumEntity),
        ("reference_reason_codes", ReferenceReasonEnumEntity),
        ("reference_step_codes", ReferenceStepEnumEntity),
    ):
        assert set(re.findall(r"\('([a-z-]+)', false,", tables[table]["seed"])) == set(entity.codes()), table


def test_public_owner_actions_have_local_contracts_and_class_named_modules():
    import re
    from importlib import import_module

    from maxitor_plugin_sdk import references

    for stem in ("ResolveReferenceTarget", "GuardReferenceRemoval", "OpenReferenceTarget", "ReserveReference",
                 "ConfirmReference", "ReleaseReference", "CancelReference", "ReferenceStatus",
                 "ReadReferenceCandidates", "ReadReferenceSourceVisibility"):
        action_name = stem + "Action"
        module = getattr(references, action_name).__module__
        expected = re.sub(r"(?<!^)(?=[A-Z])", "_", action_name).lower()
        assert module.rsplit(".", 1)[-1] == expected
        for suffix in ("Params", "Result"):
            contract = getattr(import_module(module), stem + suffix)
            assert contract.__module__ == module
            assert contract.model_config.get("frozen")
    assert len(references.__all__) == len(set(references.__all__))
    assert all(getattr(references, name) is not None for name in references.__all__)
