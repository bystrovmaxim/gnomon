# Data model · Optional plugin dependencies

[Specification](spec.md) · [Declaration contract](contracts/passport.md) · [Access contract](contracts/access.md)

## Ownership and cardinality

A consumer and a provider are roles of two releases in one directed relationship. A release can participate on either side of any number of relationships. An organization selects at most one live installation per package. Two organizations may select different releases of the same package.

| Existing record | Meaning in this feature |
| --- | --- |
| `plugin` and `plugin_version` | Canonical passport ID, short name, visibility, version, release ID, digest and compatibility evidence. Visibility of an offer is distinct from selection. |
| `plugin_dependency` | Required plugin edges only. Its existing history, required blockers and event readers keep their meaning. |
| `plugin_extension_requirements` | Required core extensions only. Extension keys occupy a separate namespace. |
| `plugin_node` | Ordered declarations owned by a release. Retain every node, including an attachment whose provider is absent. |
| `organization_plugin` and `organization_plugin_versions` | Selected release and installation lifecycle. The exact open period identifies the current selection even after returning to the same release. |
| Membership, approval and process records | Existing authoritative facts. Membership controls the actor, approvals restrict protected operations and a process supplies an address. A stopped process cannot change a declaration. |

## New release records

In the configured `plugins` schema, add the following two tables to the same snapshot builder as [extension requirements](../../packages/maxitor/maxitor-core/schema/plugins/plugin_extension_requirements.py). The declaration is immutable for a reviewed release.

| `plugin_optional_dependencies` column | PostgreSQL type | Meaning |
| --- | --- | --- |
| `id` | UUID, primary key | Stable declaration identity assigned at review. |
| `plugin_version_id` | UUID, required FK | Exactly one consumer `plugin_version.id`. A release owns zero or more declarations. |
| `passport_id` | text, required | Expected global provider ID, which may never be installed. No FK to a provider. |
| `provider_name` | text, required | Expected short name used for navigation and gateway addresses. |
| `version_range` | text, required | Validated release range as declared. |
| `created_at` | timestamptz, required | The review transaction's change time. |
| `updated_at` | timestamptz, nullable | Null until changed. No database-generated business values. |

Require uniqueness of `(plugin_version_id, passport_id)` and `(plugin_version_id, provider_name)`. Index the provider ID for reverse lookup. Reject collisions across required and optional declarations before inserting either set. Membership in this table means optional. A dependency appears in exactly one set. The source locator stays in the reviewed wheel.

`plugin_optional_dependency_versions` carries the same business columns, `id` and service times. Use the [existing period convention](../../packages/maxitor/maxitor-core/schema/plugins/plugin_extension_requirement_versions.py) with primary key `(id, valid_from_at)`, nullable `valid_to_at`, generated half-open `valid_during`, opening actor and operation, optional closing actor and operation, one open interval and no overlapping intervals. A system operation may have no actor. Write review, both declaration sets, first intervals and navigation in one transaction. A failed review leaves no usable partial release.

### AOA model

One consumer release owns zero or more optional declarations. Each declaration has exactly one owning release. Keep the provider's passport ID as an external identity until the organization selects an actual installation.

- Move `PluginVersionCoreEntity` and its `PluginVersionLifecycle` together to `datamodel/plugins/plugin_version_core_entity.py`. Declare `optional_dependencies` as the inverse collection of `plugin_version`. Preserve the existing required dependencies and every other relation.
- Define `PluginOptionalDependencyCoreEntity` in `datamodel/plugins/plugin_optional_dependency_core_entity.py`. Its mandatory `plugin_version` points to the owning release. Use the existing composition and inverse conventions for release children.
- Keep existing imports from `plugins/entities.py` working by re-exporting the moved names. Resolve forward references once both sides are loaded. Verify a single registered class per entity, unchanged lifecycle transitions and both directions of the link. Leave unrelated entities in place.

### Transaction ownership

Use one `PluginRegistryStorage` per registry operation in this feature. Its direct base is `PostgresStorage`, the [specialized PostgreSQL manager in the pinned AOA](../../external/aoa/packages/aoa-action-machine/src/aoa/action_machine/resources/postgres/postgres_storage.py) referred to in constitution rule 26. Bind it to the calling process's existing role with exactly one of `pool=` or `connection_params=`. Core and installer retain separate privileges.

For each affected transaction move the necessary registry reads, guards and writes together to this manager. That includes release and declaration review, organization selection with its history and the final deployment or handover writes belonging to that transaction. Preserve the current SQL, lock ordering and rollback semantics. Leave unrelated users of `PluginsStorage` and `DeployStorage` alone. Do not add optional-dependency methods to those classes, inherit their application bases, wrap another storage manager or open another connection inside a transaction.

Declare full or partial entity results with `@entities` on the manager and its own `PluginRegistryStorageWrapper`. Include required dependencies and nodes. Keep transport and explicit SQL in the manager. The outer action controls the transaction through the manager. Nested actions that need I/O receive only its dedicated `SqlStorageWrapper` subclass through `get_wrapper_class()`. The wrapper declares `@meta` and returns its own class from `get_wrapper_class()`. Reject nested open, begin, commit, rollback and close. Pass typed facts directly to the connection decision. Keep eligibility in action aspects and intervals in the existing version mechanism.

## Schema and permissions

- The core owns the plugin registry. Use its configured physical schema and search path. The core reads release metadata and controls organization selections, access and grants. Give `maxitor_installer` only SELECT and INSERT on the two new tables. It uses existing lifecycle privileges for installation. Plugins, the runner's plugin containers and extensions get no new registry grants.
- The existing organization schema owns membership and identity. The platform owns extension activation. Reuse existing projections and grants. Keep approval contents private to the core. The installer can never grant access. Use the existing protected activation checks and previously approved handover proof for restricted releases.
- Each plugin retains control of its own storage. No cross-plugin database references, data copies for discovery, new organization-wide connection table or extra service. The example consumer has no business tables.
- Add one current snapshot file per table or view under `schema/plugins/`, update its domain README, offline [builder](../../packages/maxitor/maxitor-core/schema/build.py) and schema parity checks. Emit the additive `0013` deployment SQL from that snapshot through the existing plugins migrator after `plugin_version`. Leave historical SQL unchanged. Existing releases have zero optional rows. Verify an empty install and a populated upgrade have identical new objects, comments and permissions, including custom schema names. Application rollback leaves the additive structures in place. Older cores must refuse unsupported passports.

### Approval checks during installation

The core owns `plugins.installing_approvals_view`. Follow the [existing installer projection](../../packages/maxitor/maxitor-core/schema/plugins/enabled_extensions_view.py) and grant only SELECT on this view to `maxitor_installer`. No grants on the private approval tables or their history. Deny public, plugin and extension access. Generate the view after its inputs, with column descriptions and the configured schema names.

For each open `installing` attempt expose one row per relevant approval-protected selection, including a selection with no approval. Project `organization_id`, `attempt_id`, `attempt_started_at`, `organization_plugin_id`, `plugin_version_id` and the three boolean facts below. These identifiers and the opening time come from the existing installation periods. Include both directions, substituting the pinned candidate at both instants. Match the exact organization, installation, release, reviewed digest and scope. Use the grant history at the opening instant and the current record under the final guards.

- `approved_at_review` and `approved_now` report whether a matching grant covered each instant.
- `same_generation` is true for the same uninterrupted grant or for continuous absence. A revoke followed by reapproval is a change even within one second.

Limit the view to the pending attempt and relevant protected selections. Exclude actor, grant ID, generation value, payload and unrelated grants. When the attempt ends, its rows disappear. Read expected protected selections from the registry independently of the view. For this attempt return the observed selections and each matching subset as partial installation entities. The action compares identities and subsets and refuses a change, missing evidence or ambiguous history. An established absence on both sides simply leaves that optional relationship unavailable. Keep the existing activation trigger and the separate core-authorized approval check for controlled handover.

## Derived state for one organization

Use a consistent set of selections, releases, grants and declarations plus an optional proposed change. A proposal replaces the selected release for its ID. Compute the connection first, then the outcome for each declared attachment. The following table concerns otherwise valid declarations. Authorization of individual people and objects follows separately.

| Condition | Administrator sees | SDK connection | Attached branch | Effect on consumer |
| --- | --- | --- | --- | --- |
| Consumer inactive | Inactive consumer | No authenticated caller | Hidden | No plugin access |
| Provider absent, pending, failed, removing or removed | Missing active installation | false | Hidden | Independent pages work |
| Selected provider disabled | Disabled | false | Hidden | Independent pages work |
| Wrong identity, different name, unsupported range or incompatible contract | Compatibility reason within visible inventory | false | Hidden | No substitution |
| Existing necessary approval missing or revoked | Approval required | false | Hidden | No implicit grant |
| Eligible pair, no attachment declared | Connected | true | None requested | Authorized API calls work |
| Eligible pair, one target or inherited key missing | Connected, affected page unavailable | true | Only that branch and descendants hidden | Other pages and API continue |
| Eligible pair, valid targets | Connected | true | Each eligible branch once | Check each actor and object |
| Eligible pair, process unavailable | Connection retained, temporary failure on use | true | Retain authorized structure | Retry the same source |

An API call or a page may still be denied to an individual. Do not reveal the existence of a restricted object. A failed lookup is never evidence of a new permission.

## Transition invariants

1. Evaluate the full proposed set, including incoming and outgoing edges. A valid enable, disable, replacement, return to a previous version or loss of selection affects only its organization. A new catalog offer alone changes no installation.
2. Every required edge keeps its current checks. Form the active graph from enabled, eligible direct connections including API-only edges. Traverse in stable identity order. An active cycle refuses the entire proposed activation with a closed chain. A missing navigation target cannot break a cycle for admission purposes.
3. Keep the dependency decision derived. Commit the single lifecycle change and its history together. Readers see the preceding or succeeding coherent state. On failure retain the prior connections and approvals. A failed new install may retain its ordinary failed-attempt record.
4. A new open installation period or approval generation invalidates authority for the previous one, including disable and re-enable within a second. Use full timestamp precision. Keep the queue, event subscription periods and time-travel history independent of authorization at the current moment.
