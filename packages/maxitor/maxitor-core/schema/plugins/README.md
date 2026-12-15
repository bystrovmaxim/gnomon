# Plugin admission

## Activated extensions

`enabled_extensions_view` is the read-only projection of the platform's current activation table.

Create the view after the platform tables. The platform supplies its data.
No other domain references the view. This projection covers extension admission
only. Marketplace versions and installation state have their own migrations.

The core owns the view in the configured plugins schema. The platform schema
follows it on the migrator's local search path. The installer can read the
extension key, distribution, version, digest and generation to check a candidate.
It cannot update activation records through the view. Plugin logins have no grant.

## Stored requirements

1. `plugin_extension_requirements` records the extension key and range declared by
   one plugin version. The required reference points to `plugin_version.id`.
   A plugin version can have zero or more requirements. A unique constraint
   prevents duplicate keys per version. A separate index supports reverse lookup.
2. `plugin_extension_requirement_versions` records each requirement's half-open
   periods. Each UUID has at most one open period and no overlapping periods.

Migration `0010` follows the marketplace version table and the installer view.
A format 3 version has no rows. An extension target may be absent when the
installer accepts the plugin. It stores ordinary plugin dependencies separately
in `plugin_dependency`. The two new tables grant the installer only SELECT and
INSERT. The existing version transaction writes the requirement and its history
together. No plugin login receives access.
