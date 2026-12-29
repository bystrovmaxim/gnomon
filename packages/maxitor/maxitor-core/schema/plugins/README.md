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

## Event declarations and organization journals

[Migration 0011](../../maxitor/core/migrations/plugins/0011_event_registry.sql) creates the release registry. A draft enters the marketplace with its declarations and their first history intervals in one transaction. A refusal or failed insert rolls back the entire review. Older versions keep their own records. The two dictionaries `channel_codes` and `level_codes` supply the allowed values.

| Record | Meaning |
| --- | --- |
| `plugin_event_types` | One organization event per plugin version and local name. The canonical payload schema and SHA-256 preserve its public shape. |
| `plugin_event_offers` | One allowed channel and level pair per event type. A type with zero pairs is outside ordinary subscriptions. |
| `plugin_event_subscriptions` | One ordered declaration per version. The writer is the core or a direct dependency. The receiver schema records the actual action, route, role and envelope. |
| `plugin_event_names`, `plugin_event_channels`, `plugin_event_levels` | One row per explicit value. Each wildcard sets its own flag on the parent and leaves that dimension empty. |
| `plugin_event_captures` | Capture capability, format and catalog digest. An absent row means unavailable coverage, including an original SDK 1.x release. |
| `plugin_event_journals` | A request from the reserved Event Log package for a restricted organization receiver. |
| `organization_journal_grants` | One approval period for the exact organization, installation, plugin version and wheel digest. Only one grant per organization may remain open. A generation identifies the approval. Closing an interval preserves its actors and timestamps. |

Every declaration and grant has a separate half-open version history. The installer can read the dictionaries and read and insert release declarations and their histories. The core alone owns grant records. An extension or plugin has no direct access. Activation rechecks installed subscribers against the proposed core, and admitting a new writer rechecks its dependents. A compatible replacement still needs explicit approval to preserve a continuous grant.

The [activation trigger](../../maxitor/core/migrations/plugins/0012_journal_approval.sql) checks the active release against the current grant when enabling Event Log or changing its selected version. The installer retains its original privileges. A missing, closed or mismatched approval aborts the activation.

Run `python packages/maxitor/maxitor-core/tests/event_registry_postgres.py` from the repository root in the development environment to compare a fresh database with an upgrade. The test uses two disposable PostgreSQL 16 containers with no network or persistent volumes.

## Optional plugin declarations

[Migration 0013](../../maxitor/core/migrations/plugins/0013_plugin_optional_dependencies.sql) adds
`plugin_optional_dependencies` and `plugin_optional_dependency_versions`. Each reviewed release owns the
provider ID, short name and accepted range. The provider can be absent. Existing releases have no optional
declarations. The installer may select and insert both records. An optional declaration alone grants no access to events.

`installing_approvals_view` shows the installer the presence and continuity of consent for a pending installation
and its protected peers. The period start distinguishes retries. The core retains grant contents. The view loses
the attempt when its installing period closes. Application rollback leaves these additive objects in place.

Run `python packages/maxitor/maxitor-core/tests/optional_dependencies_postgres.py` to exercise fresh and
populated PostgreSQL 16 databases in isolated containers.


## Optional event periods

[Migration 0014](../../maxitor/core/migrations/plugins/0014_plugin_event_periods.sql) records a half-open
interval for each concrete event, channel, level and input kind. Two composite foreign keys share the
organization and reference distinct subscriber and provider installations. The channel and level use the
same dictionaries as the reviewed release. A named input and a full input have independent starts.

PostgreSQL excludes overlaps and enforces one open period per match. The provider index locates active
recipients. The reverse index preserves access to the subscriber's prior matches. Outstanding revocations
have a separate recovery index. The installer may open a period or close it once. Only the core records
loss of access and confirms that the extension settled the corresponding work. The queue stores the opaque
identity and has no access to this schema.

## Protected reference declarations

[Migration 0015](../../maxitor/core/migrations/plugins/0015_plugin_references.sql) adds four tables to
the plugins schema after `plugin_version`. Each declaration belongs to one reviewed release. An older
release can have zero declarations. Organization selections determine which declarations apply.

| Table | Stored declaration |
| --- | --- |
| `plugin_reference_targets` | One public target type per owner release, with its contract version. |
| `plugin_reference_uses` | One combination of owner passport, target type, source type and relation per consumer release, with its contract version. An index locates all declarations for an owner. |
| `plugin_reference_target_versions` | Half-open history of a target declaration. |
| `plugin_reference_use_versions` | Half-open history of a use declaration. |

Both foreign keys point to the declaring release. The expected owner may be absent, so its passport ID
is a logical identity. The core checks the selected releases and their direct connection at activation.
Only the installer can insert declarations and their first history periods, together in the release
transaction. Each history permits one open period and rejects overlaps. Review and activation read
immutable declarations. Plugin logins have no access. The registry holds no individual object links.

## Accepted removal scope

Migration `0016_plugin_removal.sql` follows the reference declarations. Build the `plugin_removal` snapshot with `schema.build.compile_schema()`. Its foreign keys require the installation and release tables. The organization and installation form a single key. A unique index allows one record per release of that installation across repeated switches. The core inserts and reads this immutable evidence. The installer can read it. Business rows, progress counters and external credentials never enter the scope.

The migration takes the registry and organization schema names from the plugin migration search path. It installs `plugin_write_selection(uuid)` alongside the other organization functions. Only the plugin group gets execution through a grant. The deployment login and organization select the current enabled installation, release and continuous enabled period. Read it in a fresh statement after taking the organization lock. A missing or ambiguous result cannot authorize a write. Plugin roles acquire no registry table permissions.
