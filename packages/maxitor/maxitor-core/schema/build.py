# packages/maxitor/maxitor-core/schema/build.py
"""Compile canonical PostgreSQL snapshots offline. The migrator selects physical schemas via search_path."""

from typing import Any

from schema.extensions.extension_migrations import extension_migrations
from schema.platform.enabled_extension_versions import enabled_extension_versions
from schema.platform.enabled_extensions import enabled_extensions
from schema.platform.event_service_keys import event_service_keys
from schema.plugins.enabled_extensions_view import DESCRIPTION, GRANTS, VIEW, projection
from schema.plugins.event_registry import registry_ddl
from schema.plugins.installing_approvals_view import APPROVALS
from schema.plugins.journal_approval import ACTIVATION_GUARD
from schema.plugins.plugin_event_periods import GRANTS as PERIOD_GRANTS
from schema.plugins.plugin_event_periods import plugin_event_periods
from schema.plugins.plugin_extension_requirement_versions import plugin_extension_requirement_versions
from schema.plugins.plugin_extension_requirements import GRANTS as REQUIREMENT_GRANTS
from schema.plugins.plugin_extension_requirements import plugin_extension_requirements
from schema.plugins.plugin_optional_dependencies import GRANTS as OPTIONAL_GRANTS
from schema.plugins.plugin_optional_dependencies import plugin_optional_dependencies
from schema.plugins.plugin_optional_dependency_versions import plugin_optional_dependency_versions
from schema.plugins.plugin_reference_target_versions import plugin_reference_target_versions
from schema.plugins.plugin_reference_targets import GRANTS as TARGET_GRANTS
from schema.plugins.plugin_reference_targets import plugin_reference_targets
from schema.plugins.plugin_reference_use_versions import plugin_reference_use_versions
from schema.plugins.plugin_reference_uses import GRANTS as USE_GRANTS
from schema.plugins.plugin_reference_uses import plugin_reference_uses
from schema.plugins.plugin_removal_scopes import GRANTS as REMOVAL_GRANTS
from schema.plugins.plugin_removal_scopes import plugin_removal_scopes
from schema.plugins.plugin_write_selection import SELECTION
from sqlalchemy import Table
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import (
    AddConstraint,
    CreateIndex,
    CreateTable,
    SetColumnComment,
    SetConstraintComment,
    SetTableComment,
)

_DIALECT = postgresql.dialect()  # type: ignore[no-untyped-call]  # SQLAlchemy exposes an untyped dialect constructor.


def _compile(statement: Any, namespace: str) -> str:
    """Strip the canonical qualifier only in command text, preserving technical descriptions."""
    text = "\n".join(line.rstrip() for line in str(statement.compile(dialect=_DIALECT)).strip().splitlines())
    sql, separator, description = text.partition(" IS '")
    return sql.replace(f"{namespace}.", "") + separator + description


def _table(table: Table, *, include_indexes: bool = True) -> str:
    namespace = str(table.schema)
    sql = _compile(CreateTable(table), namespace)
    lines = []
    for row in sql.splitlines():
        row = row.rstrip().expandtabs(4)
        key = row.strip().split(" ")[0]
        if key in table.c and table.c[key].nullable:
            row = row.removesuffix(",") + " NULL" + ("," if row.endswith(",") else "")
        lines.append(row)
    commands = ["\n".join(lines), _compile(SetTableComment(table), namespace)]
    commands.extend(_compile(SetColumnComment(column), namespace) for column in table.columns)
    if include_indexes:
        commands.extend(_indexes(table))
    return ";\n".join(commands) + ";\n"


def _indexes(table: Table) -> list[str]:
    commands = []
    for index in sorted(table.indexes, key=lambda item: str(item.name)):
        commands.append(_compile(CreateIndex(index), str(table.schema)))
        commands.append(f"COMMENT ON INDEX {index.name} IS '{index.info['description']}'")
    return commands


def _plugin_references() -> str:
    tables = (plugin_reference_targets, plugin_reference_target_versions, plugin_reference_uses, plugin_reference_use_versions)
    definitions = "\n".join(_table(table, include_indexes=False) for table in tables)
    keys = [_compile(AddConstraint(key), "plugins") for table in tables for key in table.foreign_key_constraints]
    indexes = [sql for table in tables for sql in _indexes(table)]
    return definitions + "\n" + ";\n".join(keys + indexes) + ";\n\n" + TARGET_GRANTS + "\n" + USE_GRANTS + "\n"


def _plugin_removal() -> str:
    table = plugin_removal_scopes
    comments = [
        _compile(SetConstraintComment(key), "plugins")
        for key in sorted(table.constraints, key=lambda key: str(key.name))
    ]
    return _table(table) + ";\n".join(comments) + ";\n\n" + REMOVAL_GRANTS + "\n\n" + SELECTION + "\n"


def compile_schema() -> dict[str, str]:
    """Compile tables before the dependent view. No runtime imports or database connection."""
    tables = _table(enabled_extensions) + "\n" + _table(enabled_extension_versions)
    view = f"CREATE VIEW {VIEW} AS\n{_compile(projection, 'platform')};\nCOMMENT ON VIEW {VIEW} IS '{DESCRIPTION}';\n"
    for column in projection.selected_columns:
        view += f"COMMENT ON COLUMN {VIEW}.{column.name} IS '{column.comment}';\n"
    requirements = _table(plugin_extension_requirements) + "\n" + _table(plugin_extension_requirement_versions)
    optional = _table(plugin_optional_dependencies) + "\n" + _table(plugin_optional_dependency_versions)
    return {
        "plugin_references": _plugin_references(),
        "plugin_removal": _plugin_removal(),
        "plugin_optional_dependencies": optional + "\n" + OPTIONAL_GRANTS + "\n\n" + APPROVALS,
        "plugin_event_periods": _table(plugin_event_periods) + "\n" + PERIOD_GRANTS,
        "platform": tables,
        "event_service_keys": _table(event_service_keys),
        "event_registry": registry_ddl(_table),
        "journal_approval": ACTIVATION_GUARD,
        "extensions": _table(extension_migrations),
        "plugins": view + GRANTS + "\n",
        "plugin_requirements": requirements + "\n" + REQUIREMENT_GRANTS + "\n",
    }


if __name__ == "__main__":
    for domain, ddl in compile_schema().items():
        print(f"-- {domain}\n{ddl}")
