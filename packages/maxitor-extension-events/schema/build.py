"""Compile the initial events snapshot for the approved search path without a database."""

from pathlib import Path

from events.event_submissions import event_submissions
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable, SetColumnComment, SetTableComment


def compile_schema() -> str:
    table = event_submissions
    dialect = postgresql.dialect()  # type: ignore[no-untyped-call]
    ddl = str(CreateTable(table).compile(dialect=dialect)).strip()
    lines = []
    for line in ddl.splitlines():
        line = line.expandtabs(4).rstrip()
        name = line.strip().split(" ")[0]
        if name in table.c and table.c[name].nullable:
            line = line.removesuffix(",") + " NULL" + ("," if line.endswith(",") else "")
        lines.append(line)
    statements = ["\n".join(lines), str(SetTableComment(table).compile(dialect=dialect))]
    statements.extend(str(SetColumnComment(col).compile(dialect=dialect)) for col in table.columns)
    return (";\n".join(statements) + ";\n").replace("ext_events.", "")


if __name__ == "__main__":
    path = Path(__file__).resolve().parents[1] / "src/maxitor_events/migrations/0001_event_submissions.sql"
    path.write_text(compile_schema(), encoding="utf-8")
