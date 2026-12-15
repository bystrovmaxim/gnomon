# packages/maxitor/maxitor-core/maxitor/core/extensions/migrate.py
"""Verify the historical prefix of every release before executing any pending extension SQL."""

import hashlib
import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from maxitor.core.datamodel.extensions.extension_migration import ExtensionMigrationCoreEntity
from maxitor.core.storage.extension_migrations_storage import ExtensionMigrationsStorage
from packaging.version import InvalidVersion, Version
from pglast import parser

# The runner exclusively owns the transaction and connection identity. Server-side checks
# remain authoritative for statement forms whose legality depends on database state.
_OUTSIDE_FILE = frozenset(
    {
        "TransactionStmt",
        "AlterSystemStmt",
        "CreatedbStmt",
        "DropdbStmt",
        "CreateTableSpaceStmt",
        "DropTableSpaceStmt",
        "CreateSubscriptionStmt",
        "AlterSubscriptionStmt",
        "DropSubscriptionStmt",
        "DiscardStmt",
        "CreateRoleStmt",
        "AlterRoleStmt",
        "DropRoleStmt",
        "CreateSchemaStmt",
        "GrantRoleStmt",
    }
)


def _unsafe(statement: dict[str, Any]) -> bool:
    ((kind, options),) = statement.items()
    if kind in _OUTSIDE_FILE or options.get("concurrent"):
        return True
    if kind == "VariableSetStmt":
        return options.get("name") in {"role", "session_authorization", "transaction", "search_path"}
    if kind == "VacuumStmt":
        return bool(options.get("is_vacuumcmd"))
    if kind == "ReindexStmt":
        return options["kind"] not in {"REINDEX_OBJECT_INDEX", "REINDEX_OBJECT_TABLE"} or any(
            parameter["DefElem"]["defname"] == "concurrently" for parameter in options.get("params", [])
        )
    return False


@dataclass(frozen=True, slots=True)
class Script:
    """The digest always covers the exact bytes from the approved wheel."""

    name: str
    sql: str = field(repr=False)
    sha256: str

    @classmethod
    def read(cls, identity: str, name: str, data: bytes) -> "Script":
        """Use the PostgreSQL parser so quoted text, comments and function bodies remain intact."""
        try:
            sql = data.decode("utf-8")
            statements = json.loads(parser.parse_sql_json(sql))["stmts"]
            if not statements or "\0" in sql or any(_unsafe(item["stmt"]) for item in statements):
                raise ValueError
        except (parser.ParseError, ValueError, KeyError, RecursionError):
            raise ValueError(f"{identity}: migration {name} is invalid or cannot run in a file transaction") from None
        return cls(name, sql, hashlib.sha256(data).hexdigest())


def pending(
    identity: str,
    version: str,
    files: tuple[Script, ...],
    rows: tuple[ExtensionMigrationCoreEntity, ...],
    *,
    enabled_version: str | None = None,
) -> tuple[Script, ...]:
    """An enabled row may lag the ledger. Both constrain the release allowed to start."""
    try:
        floor = max((Version(row.release_version) for row in rows), default=None)
        if enabled_version and (floor is None or Version(enabled_version) > floor):
            floor = Version(enabled_version)
        requested = Version(version)
    except InvalidVersion:
        raise ValueError(f"{identity}: invalid ledger or release version") from None
    if floor is not None and requested < floor:
        raise ValueError(f"{identity}: requested {version} below release floor {floor}")
    if len(files) < len(rows):
        raise ValueError(f"{identity}: missing historical migration {rows[len(files)].name}")
    for ordinal, row in enumerate(rows, start=1):
        script = files[ordinal - 1]
        if (row.ordinal, row.name, row.sha256) != (ordinal, script.name, script.sha256):
            raise ValueError(f"{identity}: historical migration {ordinal} differs from {script.name}")
    return files[len(rows) :]


async def apply_pending(
    storage: ExtensionMigrationsStorage, identity: str, version: str, files: tuple[Script, ...], completed: int
) -> None:
    """One durable commit per file. Never include driver diagnostics or SQL text in a refusal."""
    for number, script in enumerate(files, start=completed + 1):
        record = ExtensionMigrationCoreEntity(
            id=uuid4(),
            ordinal=number,
            name=script.name,
            sha256=script.sha256,
            release_version=version,
            created_at=datetime.now(UTC),
            updated_at=None,
        )
        try:
            await storage.apply(identity, script.sql, record)
        except Exception:
            raise ValueError(f"{identity}: migration {script.name} failed") from None
