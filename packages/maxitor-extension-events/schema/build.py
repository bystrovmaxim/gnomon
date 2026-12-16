"""Compile the initial events snapshot for the approved search path without a database."""

from pathlib import Path

from events.channel_codes import CODES as CHANNELS
from events.channel_codes import channel_codes
from events.event_acceptances import event_acceptances
from events.event_deliveries import event_deliveries
from events.event_queue_heads import event_queue_heads
from events.event_queues import event_queues
from events.event_rate_windows import event_rate_windows
from events.event_refusals import event_refusals
from events.event_skips import event_skips
from events.event_submissions import event_submissions
from events.event_writer_statuses import event_writer_statuses, writer_statuses
from events.level_codes import CODES as LEVELS
from events.level_codes import level_codes
from events.reason_codes import CODES as REASONS
from events.reason_codes import reason_codes
from events.resolution_codes import CODES as RESOLUTIONS
from events.resolution_codes import resolution_codes
from sqlalchemy import Table
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateIndex, CreateTable, SetColumnComment, SetTableComment

DICTIONARIES = {channel_codes: CHANNELS, level_codes: LEVELS, reason_codes: REASONS, resolution_codes: RESOLUTIONS}
TABLES = (
    event_acceptances,
    event_refusals,
    event_queues,
    event_queue_heads,
    event_deliveries,
    event_skips,
    event_writer_statuses,
    event_rate_windows,
)


def compile_schema(table: Table = event_submissions) -> str:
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
    for index in sorted(table.indexes, key=lambda idx: str(idx.name)):
        statements.append(str(CreateIndex(index).compile(dialect=dialect)))
    return (";\n".join(statements) + ";\n").replace("ext_events.", "")


def routing_schema() -> str:
    parts = []
    for table, codes in DICTIONARIES.items():
        parts.append(compile_schema(table))
        values = ",\n".join(
            f"    ('{code}', '{code.replace('_', ' ').capitalize()}', false, CURRENT_TIMESTAMP, NULL)" for code in codes
        )
        parts.append(
            f"INSERT INTO {table.name} (code, display_name, is_obsolete, created_at, updated_at) VALUES\n{values};\n"
        )
    historical = writer_statuses(original=True)
    parts.extend(compile_schema(historical if table is event_writer_statuses else table) for table in TABLES)
    parts.append(
        "INSERT INTO event_refusals (id, writer_key, event_id, reason_code, created_at)\n"
        "SELECT gen_random_uuid(), writer_key, id, reason, created_at FROM event_submissions WHERE reason IS NOT NULL;\n"
    )
    return "\n".join(parts)


def health_schema() -> str:
    table = event_writer_statuses
    return (
        "ALTER TABLE event_writer_statuses ADD COLUMN refusals BIGINT NOT NULL DEFAULT 0, ADD COLUMN error TEXT NULL;\n"
        "ALTER TABLE event_writer_statuses ALTER COLUMN refusals DROP DEFAULT;\n"
        f"COMMENT ON COLUMN event_writer_statuses.refusals IS '{table.c.refusals.comment}';\n"
        f"COMMENT ON COLUMN event_writer_statuses.error IS '{table.c.error.comment}';\n"
    )


if __name__ == "__main__":
    path = Path(__file__).resolve().parents[1] / "src/maxitor_events/migrations/0001_event_submissions.sql"
    if not path.exists():
        path.write_text(compile_schema(), encoding="utf-8")
    if not path.with_name("0002_events.sql").exists():
        path.with_name("0002_events.sql").write_text(routing_schema(), encoding="utf-8")
    path.with_name("0003_writer_health.sql").write_text(health_schema(), encoding="utf-8")
