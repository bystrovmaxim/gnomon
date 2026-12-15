# packages/maxitor/maxitor-core/maxitor/core/storage/extension_migrations_storage.py
"""The extension's own database login can read and append to an existing ledger only."""

from maxitor.core.datamodel.extensions.extension_migration import ExtensionMigrationCoreEntity
from maxitor.core.schemas import identifier

from aoa.action_machine.intents.entities import entities
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.resources.postgres import PostgresStorage

_ACCESS = """
SELECT current_user AS role, current_schema() AS schema, t.oid IS NOT NULL AS ledger,
       n.nspowner = 'maxitor_installer'::regrole AND t.relowner = n.nspowner AND t.relkind = 'r'
       AND has_schema_privilege(current_user, n.oid, 'USAGE')
       AND has_schema_privilege(current_user, n.oid, 'CREATE')
       AND has_table_privilege(current_user, t.oid, 'SELECT')
       AND has_table_privilege(current_user, t.oid, 'INSERT')
       AND NOT has_table_privilege(current_user, t.oid, 'UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
       AND NOT (r.rolsuper OR r.rolcreatedb OR r.rolcreaterole OR r.rolreplication OR r.rolbypassrls)
       AND NOT EXISTS (SELECT 1 FROM pg_auth_members WHERE member=r.oid) AS permissions
FROM pg_roles r
LEFT JOIN pg_namespace n ON n.nspname = $1
LEFT JOIN pg_class t ON t.relnamespace=n.oid AND t.relname='extension_migrations'
WHERE r.rolname = current_user
"""
_COLUMNS = "id, ordinal, name, sha256, release_version, created_at, updated_at"


@meta(description="Read the private migration history and append one committed SQL file under the extension login")
@entities(ExtensionMigrationCoreEntity)
class ExtensionMigrationsStorage(PostgresStorage):
    """One login per identity. No installer connection or ledger creation path is available."""

    async def ledger(self, identity: str) -> tuple[ExtensionMigrationCoreEntity, ...]:
        """A provisioned table with no rows is the only valid beginning of a history."""
        name = f"ext_{identity}"
        access = await self._fetchrow(_ACCESS, (name,))
        if not access or access["role"] != name or access["schema"] != name:
            raise ValueError(f"{identity}: expected role and private schema {name}")
        if not access["ledger"]:
            raise ValueError(f"{identity}: missing {name}.extension_migrations")
        if not access["permissions"]:
            raise ValueError(f"{identity}: invalid grants for {name}.extension_migrations")
        rows = await self._fetch(f"SELECT {_COLUMNS} FROM {identifier(name)}.extension_migrations ORDER BY ordinal")
        return tuple(ExtensionMigrationCoreEntity(**dict(row)) for row in rows)

    async def apply(self, identity: str, sql: str, record: ExtensionMigrationCoreEntity) -> None:
        """Commit the SQL and its digest together. A failed file leaves earlier files intact."""
        table = f"{identifier(f'ext_{identity}')}.extension_migrations"
        await self.begin()
        try:
            await self._execute(sql)
            await self._execute(
                f"INSERT INTO {table} ({_COLUMNS}) VALUES ($1, $2, $3, $4, $5, $6, $7)",
                (
                    record.id,
                    record.ordinal,
                    record.name,
                    record.sha256,
                    record.release_version,
                    record.created_at,
                    record.updated_at,
                ),
            )
            await self.commit()
        except BaseException:
            await self.rollback()
            raise
