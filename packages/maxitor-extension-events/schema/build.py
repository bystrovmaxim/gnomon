"""Compile the events snapshot and its immutable SQL prefix for the approved search path offline."""

from pathlib import Path

from events.channel_codes import CODES as CHANNELS
from events.channel_codes import channel_codes
from events.event_acceptances import event_acceptances
from events.event_deliveries import PERIOD_CHECKS, deliveries, event_deliveries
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
            f"    ('{code}', '{code.replace('_', ' ').capitalize()}', false, CURRENT_TIMESTAMP, NULL)"
            for code in codes
            if table is not resolution_codes or code != "revoked"
        )
        parts.append(
            f"INSERT INTO {table.name} (code, display_name, is_obsolete, created_at, updated_at) VALUES\n{values};\n"
        )
    original = {
        event_writer_statuses: writer_statuses(original=True),
        event_deliveries: deliveries([(None, "resolution_code IN ('delivered', 'skipped', 'ineligible')")]),
    }
    parts.extend(compile_schema(original.get(table, table)) for table in TABLES)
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


def period_schema() -> str:
    """Alter the partition root so existing and future days inherit the same checks."""
    dialect = postgresql.dialect()  # type: ignore[no-untyped-call]
    columns = ("optional_period_id", "attempt_id", "last_failed_delivery_at")
    sql = [
        """INSERT INTO resolution_codes (code, display_name, is_obsolete, created_at, updated_at)
VALUES ('revoked', 'Access revoked', false, CURRENT_TIMESTAMP, NULL);
DO $migration$
DECLARE old_check name;
BEGIN
    SELECT conname INTO STRICT old_check FROM pg_constraint
    JOIN pg_attribute ON attrelid = conrelid AND conkey = ARRAY[attnum]
    WHERE conrelid = 'event_deliveries'::regclass AND contype = 'c' AND attname = 'resolution_code';
    EXECUTE format('ALTER TABLE event_deliveries DROP CONSTRAINT %I', old_check);
END $migration$"""
    ]
    for name in columns:
        column = event_deliveries.c[name]
        sql.append(f"ALTER TABLE event_deliveries ADD COLUMN {name} {column.type.compile(dialect=dialect)} NULL")
        sql.append(str(SetColumnComment(column).compile(dialect=dialect)))
    for name, condition in PERIOD_CHECKS.items():
        sql.append(f"ALTER TABLE event_deliveries ADD CONSTRAINT {name} CHECK ({condition})")
    index = next(idx for idx in event_deliveries.indexes if idx.name == "event_pending_periods")
    sql.append(str(CreateIndex(index).compile(dialect=dialect)))
    sql.append("""UPDATE event_deliveries SET last_failed_delivery_at = updated_at
WHERE attempts > 0 AND resolved_at IS NULL AND updated_at IS NOT NULL
  AND last_error_code IN ('timeout', 'invalid_receipt', 'receiver_unavailable')""")
    return (";\n".join(sql) + ";\n").replace("ext_events.", "")


if __name__ == "__main__":
    path = Path(__file__).resolve().parents[1] / "src/maxitor_events/migrations/0001_event_submissions.sql"
    if not path.exists():
        path.write_text(compile_schema(), encoding="utf-8")
    if not path.with_name("0002_events.sql").exists():
        path.with_name("0002_events.sql").write_text(routing_schema(), encoding="utf-8")
    if not path.with_name("0003_writer_health.sql").exists():
        path.with_name("0003_writer_health.sql").write_text(health_schema(), encoding="utf-8")
    path.with_name("0004_optional_event_periods.sql").write_text(period_schema(), encoding="utf-8")
