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
from sqlalchemy import Table
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateIndex, CreateTable, SetColumnComment, SetTableComment

_DIALECT = postgresql.dialect()  # type: ignore[no-untyped-call]  # SQLAlchemy exposes an untyped dialect constructor.


def _compile(statement: Any, namespace: str) -> str:
    """Strip the canonical qualifier only in command text, preserving technical descriptions."""
    text = "\n".join(line.rstrip() for line in str(statement.compile(dialect=_DIALECT)).strip().splitlines())
    sql, separator, description = text.partition(" IS '")
    return sql.replace(f"{namespace}.", "") + separator + description


def _table(table: Table) -> str:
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
    for index in sorted(table.indexes, key=lambda item: str(item.name)):
        commands.append(_compile(CreateIndex(index), namespace))
        commands.append(f"COMMENT ON INDEX {index.name} IS '{index.info['description']}'")
    return ";\n".join(commands) + ";\n"


def compile_schema() -> dict[str, str]:
    """Compile tables before the dependent view. No runtime imports or database connection."""
    tables = _table(enabled_extensions) + "\n" + _table(enabled_extension_versions)
    view = f"CREATE VIEW {VIEW} AS\n{_compile(projection, 'platform')};\nCOMMENT ON VIEW {VIEW} IS '{DESCRIPTION}';\n"
    for column in projection.selected_columns:
        view += f"COMMENT ON COLUMN {VIEW}.{column.name} IS '{column.comment}';\n"
    requirements = _table(plugin_extension_requirements) + "\n" + _table(plugin_extension_requirement_versions)
    optional = _table(plugin_optional_dependencies) + "\n" + _table(plugin_optional_dependency_versions)
    return {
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
