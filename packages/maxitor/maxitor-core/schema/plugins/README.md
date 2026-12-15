# Plugin admission

1. `enabled_extensions_view` is the read-only projection of the platform's current activation table.

Create the view after the platform tables. The platform supplies its data.
No other domain references the view. This projection covers extension admission
only. Marketplace versions and installation state have their own migrations.

The core owns the view in the configured plugins schema. The platform schema
follows it on the migrator's local search path. The installer can read the
extension key, distribution, version, digest and generation to check a candidate.
It cannot update activation records through the view. Plugin logins have no grant.
