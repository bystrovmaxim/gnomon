"""Compile the reviewed storage snapshot offline. The runtime needs only the bundled manifest."""

from __future__ import annotations

import json
from importlib import import_module
from pathlib import Path
from typing import Any

from sqlalchemy import MetaData, Table
from sqlalchemy.dialects.postgresql import dialect
from sqlalchemy.schema import AddConstraint, CreateIndex, CreateTable, SetColumnComment, SetTableComment

_DIALECT = dialect()  # type: ignore[no-untyped-call]  # SQLAlchemy exposes an untyped dialect constructor.
# Catalog type names let the installer compare the manifest with pg_type without parsing DDL.
_CATALOG_TYPES = {
    "UUID": "uuid", "TEXT": "text", "INTEGER": "int4", "BIGINT": "int8", "BOOLEAN": "bool",
    "TIMESTAMP WITH TIME ZONE": "timestamptz",
}
COMMON = ("reference_admission_states", "reference_admissions")
OWNER = (
    "protected_reference_states", "reference_outcome_codes", "reference_reason_codes",
    "reference_targets", "protected_references", "reference_decisions", "reference_repair_attempts",
)
SHARED = ("reference_step_codes",)
CONSUMER = (
    "reference_error_codes", "reference_action_codes", "reference_attachment_states", "reference_operation_states",
    "reference_sources", "reference_slots", "reference_attachments", "reference_operations", "reference_steps",
)
UPDATES = {
    "reference_sources": ["closed_at", "updated_at"],
    "reference_slots": ["slot_version", "updated_at"],
    "reference_attachments": ["reference_attachment_state", "updated_at"],
    "reference_operations": [
        "reference_operation_state", "retry_count", "next_retry_at", "last_error_code", "resulting_slot_version", "updated_at",
    ],
    "reference_steps": ["acknowledged_at", "claim_id", "claim_expires_at", "updated_at"],
    "reference_targets": ["closed_at", "updated_at"],
    "protected_references": ["protected_reference_state", "updated_at"],
}
OUTPUT = Path(__file__).with_name("reference-manifest.json")


def _sql(ddl: Any) -> str:
    return "\n".join(line.rstrip() for line in str(ddl.compile(dialect=_DIALECT)).strip().splitlines())


def _create(table: Table) -> str:
    statement = _sql(CreateTable(table))
    for col in table.columns:
        if col.nullable:
            prefix = f"\t{col.name} {col.type.compile(dialect=_DIALECT)}"
            statement = statement.replace(prefix + ",", prefix + " NULL,")
    return statement


def _foreign_keys(table: Table) -> list[str]:
    """Record both ends of each relationship in the catalog's column order."""
    return sorted(
        f"{','.join(fk.columns.keys())}->{fk.referred_table.name}:{','.join(e.column.name for e in fk.elements)}"
        for fk in table.foreign_key_constraints
    )


def compile_manifest() -> list[dict[str, Any]]:
    """Resolve local foreign keys together, keeping table definitions independent."""
    metadata = MetaData()
    definitions = []
    for names, roles in (
        (COMMON + SHARED, ["owner", "consumer"]), (OWNER, ["owner"]), (CONSUMER, ["consumer"]),
    ):
        for name in names:
            module = import_module(f"maxitor_plugin_sdk.schema.references.{name}")
            original = getattr(module, name)
            table = original.to_metadata(metadata)
            descriptions = {index.name: index.info["description"] for index in original.indexes}
            for index in table.indexes:
                index.info["description"] = descriptions[index.name]
            # Cross-table resolution copies constraints from a set. Render the original creation order.
            definitions.append((table, roles, getattr(module, "SEED", ""), _create(original)))
    result = []
    for table, roles, seed, create in definitions:
        if not table.comment or any(not c.comment or c.default or c.server_default for c in table.columns):
            raise ValueError(f"missing description or unexpected default in {table.name}")
        keys = [_sql(AddConstraint(fk)) for fk in sorted(table.foreign_key_constraints, key=lambda k: k.name)]
        comments = [_sql(SetTableComment(table)), *(_sql(SetColumnComment(c)) for c in table.columns)]
        objects = [table.name, *(c.name for c in table.constraints if c.name)]
        for index in sorted(table.indexes, key=lambda i: i.name):
            objects.append(index.name)
            keys.append(_sql(CreateIndex(index)))
            description = index.info["description"].replace("'", "''")
            comments.append(f"COMMENT ON INDEX {index.name} IS '{description}'")
        result.append({
            "name": table.name, "roles": roles, "objects": sorted(objects), "columns": list(table.columns.keys()),
            "kinds": [_CATALOG_TYPES[c.type.compile(dialect=_DIALECT)] for c in table.columns],
            "primary_key": list(table.primary_key.columns.keys()),
            "parents": sorted({fk.referred_table.name for fk in table.foreign_key_constraints}),
            "foreign_keys": _foreign_keys(table),
            "create": create, "keys": keys, "comments": comments, "seed": seed,
            "insert": not seed and table.name != "reference_admissions", "update": UPDATES.get(table.name, []),
        })
    return result


if __name__ == "__main__":
    OUTPUT.write_text(json.dumps(compile_manifest(), indent=2) + "\n", encoding="utf-8")
