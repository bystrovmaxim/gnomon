# Identity, data and lifecycle

[Requirements](spec.md) · [File contracts](contracts/files.md) · [Deployment](contracts/deployment.md)

## Identities and cardinality

| Owner | Relationship | Invariant |
| --- | --- | --- |
| Installation | Zero or more extensions | One installed release per extension identifier. All organizations share the same selection. |
| Release | One wheel and one passport | Distribution name, version, extension identifier and SHA-256 bind the selection. The same identifier keeps its role and data through an update. |
| Profile | One core manifest and zero or more extensions | The profile pins the manifest by SHA-256. Include exactly one entry per proposed extension, including every identity already selected or enabled. An empty extension list cannot clear an installation. |
| Core release manifest | One Maxitor wheel and its full dependency set | Each normalized package name selects one local wheel, exact version and SHA-256 for the target environment. The generated lock identifies the manifest and core wheel by their digests. |
| Extension and socket | Many to many | Each request names one socket. Each contract permits one or more named identities. Zero connections are valid. Capacity counts distinct connected identities. |
| Extension | One role, private schema and migration ledger after preparation | Setup creates the three together. Zero or one enabled record before the first successful start, exactly one thereafter. |
| Plugin version | Zero or more extension requirements | Each requirement belongs to one plugin version and names one extension. Its target can be absent. Several versions and plugins can require the same extension. |
| Organization plugin | One exact version per installation request | The organization's installed version determines the requirements even when a newer version is offered. Only `enabled` and `disabled` block incompatible extension updates. A queued `installing` request is rechecked before enablement and becomes `failed` on conflict. |

The passport's ASCII `id` is the external `extension_key` in stored records. A row's `id` is its UUID. The distribution name identifies a wheel. A lookup always includes the dependency kind. An identically spelled plugin cannot satisfy an extension requirement.

## Stored records

The following names use the default runtime schemas. Respect `CoreSchemas` overrides. The existing `extensions` schema contains PostgreSQL facilities such as `btree_gist`. It stores no Maxitor extension data.

Apply the constitution's snapshot rules to the new definitions. Keep a complete current table definition per file under the owning package's `schema/<domain>/` with its domain README, explicit keys, indexes, descriptions, nullability and a model parity check. Compile the canonical snapshot offline, with the deployment namespace selected separately. Deliver platform and plugin changes through the existing Maxitor migration paths. Package the private ledger definition with the installer for use only in a newly created schema. Compare the resulting structure with the snapshot for both a fresh install and an upgrade. An earlier migration file is immutable.

All new current rows use a writer-assigned `id uuid` primary key, `created_at timestamptz` and nullable `updated_at timestamptz` last. Null means never changed. All other fields below are required unless stated. Use explicit column lists, unique constraints and no cascading deletes. New resources return declared AOA entities. Nested callers cannot control their transactions.

### Platform record — `platform.enabled_extensions`

One `EnabledExtension` per identity. This is the durable evidence for the missing-extension check.

| Field | Type | Meaning |
| --- | --- | --- |
| `extension_key` | text, unique | Stable identifier from the passport |
| `package_name` | text, unique | Normalized distribution owning the identity |
| `version` | text | Last successfully activated package version |
| `wheel_sha256` | text | Digest of the activated wheel |
| `generation` | text | Published deployment identifier activated with that release |

Only the core writes this record, in one transaction for the full set after successful connection. Keep the same UUID on update. A repeated start of the same generation makes no business change. Never delete a missing identity during reconciliation. A migration that committed before connection failed can put the extension's schema ahead of this row.

Provide a read-only projection in `plugins` for `maxitor_installer` with only the identity, distribution, version, digest and generation. Use an owner-defined view created by the core with explicit columns and no write grants. Keep the installer out of the rest of `platform`. No plugin role receives the projection. The ordinary core and installer can both evaluate compatibility without sharing database passwords.

### Marketplace record — `plugins.plugin_extension_requirements`

One `PluginExtensionRequirement` per distinct target of a plugin version. A version may enter the marketplace before its requirements are present.

| Field | Type | Meaning |
| --- | --- | --- |
| `plugin_version_id` | uuid, foreign key to `plugin_version.id` | Owning version, represented by a required association in the model |
| `extension_key` | text | Declared target, independent of the local enabled set |
| `version_range` | text | Validated range exactly as declared |

Unique pair `(plugin_version_id, extension_key)`. Index the reverse lookup by extension key. Keep ordinary edges in `plugin_dependency` unchanged. Extend the plugin version's model with its inverse collection. No foreign key to an enabled row, no source URL and no implicit navigation or token edge. The installer writes these records together with the accepted version. Format 3 produces zero rows. No historical passport needs rewriting.

Keep the version history for this record and for the platform record using the core's existing interval convention. Use companion tables `plugin_extension_requirement_versions` and `enabled_extension_versions` with the same business fields, the existing opening and closing metadata, an open-row index and non-overlapping periods per identity. Include the mappings alongside `PLUGIN_VERSIONED` and `VERSIONED`. Grant the installer only the new plugin-side reads and versioned writes it needs. Neither history nor diagnostics contain credentials.

### Private data — `ext_<id>`

For each new identity the installer creates the schema, a restricted login of the same name and the empty `extension_migrations` table in one transaction. The installer owns the table. Only the matching extension login receives `SELECT` and `INSERT` on it. Grant the login usage and creation in that schema alone. Keep it out of `maxitor_plugin` and all other application roles. Set an explicit private search path, quote derived identifiers and test qualified cross-schema reads and writes. A search path alone confers no isolation.

- The migration runner uses `extension_migrations` under the extension login. The table name is reserved in each private schema. Each applied file has a unique ordinal and name, the SHA-256 of its original bytes and the release version under which it committed. The ledger change and the migration commit together. A file must be transaction-safe. Reject altered, missing, reordered or inserted historical files.
- The schema floor is the highest release version recorded by a committed migration, compared with the shared version parser. A release below it cannot connect. If a later migration fails, completed changes and their floor survive. A retry begins at the first unapplied file. Check this ledger even before a platform record exists. A new ledger has zero rows. A missing table in an existing schema stops both repeat setup and startup. Neither operation may infer a fresh schema from an absent platform record.
- The probe's `observations` contain `core_version` and the common fields. Version 1.1 adds nullable `label`. Null identifies an observation predating that field. The diagnostic read verifies the original UUID and version after upgrading. Use the regular setting for new labels. No secret appears in an observation.

The [offline test](quickstart.md#check-the-observation-model-offline) compares the probe's current entity with its SQLAlchemy Core table, including the common fields. Map domain fields to columns explicitly where names differ. Check the mapping in both directions, including compatible types and nullability. `core_version` requires text and `label` permits null. Keep fresh installation and upgrade checks on the stand separate.

The extension owns its observations and its domain resource. Each generation keeps the extension role password in its own private settings file. The [settings operation](contracts/deployment.md#private-settings-operation) preserves that password for the same identity across generations. Neither the registry nor the recovery record stores it. Access to core data always goes through an approved internal action.

## Lifecycle and recovery

| Transition | Evidence that survives | Decision on next start |
| --- | --- | --- |
| Never configured | No selected deployment or enabled rows | Start normally without extensions. |
| Prepared | Selected lock, installed environment, private files and provisioned role, schema and empty ledger for each new identity | Validate the entire set before imports. A plugin cannot use a merely prepared version. |
| Migrating | One ledger row per committed file | Check the floor and digests. Resume outstanding changes only. |
| Connected | All sockets bound, no readiness yet | Publish the full enabled set in one core transaction. On failure close all bindings. |
| Enabled | Platform identity plus private ledger | Require that identity on every future start. |
| Update selected | New lock, previous enabled version until cutover | Repeat compatibility and floor checks before moving data. |
| Incomplete or incompatible | Available platform records and private data | Refuse readiness with the precise cause. For a lost ledger, restore the schema and its matching migration history together. For a failed migration, retry a corrected forward release. |

These are observations of the deployment lifecycle. They require no extra state column. The registry records enablement, the ledger records data progress and the lock records the operator's selection. None alone can stand in for the other two.
