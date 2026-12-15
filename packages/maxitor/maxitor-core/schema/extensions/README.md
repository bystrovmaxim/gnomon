# Private migration ledger

The installer creates one copy of the ledger for each new extension. The canonical
SQLAlchemy namespace `extensions` identifies the snapshot. The physical schema
is always the quoted private name `ext_<id>`. The installer owns the schema and
table. Only the matching extension login gets schema usage and creation plus
read and append access to the ledger. Each row identifies a committed migration
and the release that applied it. A missing ledger in an existing schema requires
recovery. Setup never creates a replacement.

## Stored records

1. `extension_migrations` is the core table for the ordered history of migrations committed under the extension login.

This table is created before the first migration runs. The runner supplies each
filename, digest and release from the verified wheel. There are no references
to or from other domains. Each extension describes its own business tables.

The [migration model](../../maxitor/core/datamodel/extensions/extension_migration.py)
matches this snapshot. The [serving resource](../../maxitor/core/storage/extension_migrations_storage.py)
checks the private login, schema and ledger grants before reading the ordered
history. A digest covers the original file bytes, including line endings. A
release below the highest committed migration version cannot start.

The installer ships the compiled SQL as `extensions/extension_migrations.sql`.
SQLAlchemy is a development dependency. Setup executes the checked SQL directly.
