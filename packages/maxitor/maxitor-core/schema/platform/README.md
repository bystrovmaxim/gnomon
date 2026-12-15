# Platform

The serving core owns one activation record per extension across all organizations.
A successful startup updates the current record and closes the previous history
period in the same transaction. The UUID stays fixed across releases. A failed
startup leaves the current record alone.

## Stored records

1. `enabled_extensions` is the core table for the most recent successful activation of each identity.
2. `enabled_extension_versions` is the history table for the validity periods of each core row.

The serving core supplies these facts from the selected lock. This domain has
no outgoing references. The plugins domain reads the current table through its
view after both tables and their indexes exist. Extension-owned business data
stays in the private schemas.

The canonical schema is `platform`. The core migrator sets the configured
`CoreSchemas.platform` first in the local search path. Only the core writes these
tables. The installer reads the [public projection](../plugins/README.md).

Run `python -m schema.build` from `maxitor-core` with the development dependencies
installed to inspect the compiled SQL. Apply changes in a new numbered migration.
The offline registry test compares the delivered SQL and model with the snapshot.
