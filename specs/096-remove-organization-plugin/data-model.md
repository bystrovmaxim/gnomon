# Data model · Organization plugin removal

[Specification](spec.md) · [Admission](contracts/admission.md) · [Cleanup](contracts/cleanup.md)

## Identity and existing records

| Record | Identity and facts used | Invariant |
| --- | --- | --- |
| Organization | Verified UUID resolved from the requested code | The same code, session, tab and active administrator must resolve to this organization at confirmation. |
| Plugin | Registry UUID, passport ID, declared name and title | The passport chooses the product. Only an exact match to the declared name confirms intent. |
| Organization installation | `organization_plugin(organization_id, id)` with plugin, selected release and lifecycle | This pair identifies the removal. The existing partial unique index on organization and plugin prevents overlapping live installations. A reinstall gets another ID. |
| Installation history | `organization_plugin_versions(organization_id, id, valid_from_at)` | Use each distinct release reached by this installation. Attribute the entry to the user who requested removal and use the time of the final transition for completion. |
| Release | `plugin_version.id`, plugin, reviewed wheel digest, deployment and schema identity | One release can serve many organizations. A rollback to a previous release does not create another installation. |
| Related participant | Organization, installation, release, approval, period, role and access epoch | Include disabled parties where their obligations persist. Administrative visibility limits the explanation, never the check. |

The [lifecycle model](../../packages/maxitor/maxitor-core/maxitor/core/datamodel/plugins/organization_plugin_core_entity.py) and the [marketplace constraints](../../packages/maxitor/maxitor-core/maxitor/core/migrations/plugins/0001_plugins.sql) already permit the required states. Retain the existing physical names. Preserve plugin passports, home routes and business rows. Bind object targets to their original installation. Preserve verified installation, release and period in the caller's authority until the post-lock check.

The presence registry retains at most one expiring removal review per tab. Its ID is bound to the verified tab revision and the exact installation. It disappears on consumption, replacement, expiry or process loss. It creates no registry row. Historical enabled intervals and grant records keep the recipient identities needed for [delivery recovery](contracts/admission.md).

## Transitions

| Before | Decision | Durable result |
| --- | --- | --- |
| Enabled or disabled | Open, cancel or fail review | No new installation version, change to a grant, loss of a queue position or deletion. |
| Enabled or disabled | Current authorized confirmation passes | One transition into `removing` and its verified scope in the same commit, with the reviewed authorization changes. No row has yet been deleted. |
| Removing | Work is running, interrupted, busy or temporarily unverifiable | Remain inaccessible. No duplicate job, cancel, enable, upgrade or reinstall. Preserve the accepted scope. |
| Removing | Every managed table in every accepted version is verified empty | Publish `removed` once. Release the live installation slot only at commit. |
| Removed | Marketplace accepts a new installation | New installation and authority period. The former history row remains. |
| Failed | Administrator drops an unsuccessful installation | Existing Drop path only. No removal scope, cleanup event or claim that data was erased. |

Use the existing installation history operations to identify the first worker pickup and later takeovers, with the system author and the same `removing` state. Update `updated_at` only for these ownership changes and actual transitions. Keep the original administrator and request time from the first transition into `removing`. A takeover is the only evidence for `resumed`. Group history by installation, so multiple worker runs never duplicate the removed row. See [discovery and ownership](contracts/cleanup.md#discovery-and-ownership).

For a mandatory consumer, `installing`, `enabled`, `disabled` and `removing` block the provider. A failed installation or a completed removal ceases to block. Recheck a fresh request even if the last blocker went away. An optional declaration alone never blocks. Apply protections and event obligations separately.

## Ownership before acceptance

1. Read the current row and ordered version intervals for this exact organization and installation. Verify the initial install, stable plugin identity, adjacent state transitions, a single matching open interval and the currently selected digest. Consider successful releases and the witnessed source and destination of each committed handover. Collapse repeated use of the same version.
2. Enumerate the plugin's deployed releases from the registry, including withdrawn ones. Resolve each to its trusted package, deployment and actual storage. Compare the organization's indexed presence with the identified releases. The [copy path](../../packages/maxitor/maxitor-core/maxitor/core/plugins/storage/registry_handover.py) can retain a previous source. An aborted staging copy cannot be inferred to belong to the successful installation.
3. Prove an empty start or a verified transfer for each populated release. For the original installation, require complete history from deployment and absence of an earlier successful owner. For reuse, verify the previous installation's completed cleanup, an empty destination at admission and current ownership. Check SDK installation identities wherever present. A row outside the proven chain, a conflicting identity, missing history or an unresolved transfer or restore blocks the entire operation. Never infer ownership from a name, timestamp alone or organization ID alone.
4. Verify the package layout against the actual tables, organization-leading indexes, keys and grants before acceptance. A proven absence of managed storage is valid. An expected but inaccessible schema is unknown. A backup is excluded only when identified as such by trusted deployment evidence. Refuse ambiguous archives. External data sources do not participate in deletion.
5. Freeze the accepted release set before cleanup. An intervening ordinary edit does not affect the set. Repeat the check at confirmation and reject changed membership or layout. After acceptance never expand the set on a retry. Unexpected data or changed evidence stops further deletion pending correction.

## Accepted scope

As [confirmed during clarification](spec.md#clarifications), each installation and each release has a one-to-many relationship to scope records. Participation on the parent side is optional before acceptance. Acceptance requires at least one record for that installation, including when its selected release has no managed tables. Use one small installer-readable record per distinct selected or previously used release. It fixes what the administrator authorized when later cleanup may have erased the very records used for verification. The existing installation ID serves as the operation identity. The fact is immutable and operational, like a receipt. It stores no business data, row counts, cursor, queue, retry timer or job status.

Proposed snapshot `packages/maxitor/maxitor-core/schema/plugins/plugin_removal_scopes.py`, table `plugins.plugin_removal_scopes`. One definition in the plugins domain. Apply schema naming from `CoreSchemas`.

| Column | Type | Meaning |
| --- | --- | --- |
| `id` | UUID, required | Assigned by the accepting action, no default. |
| `organization_id` | UUID, required | Shared organization component of the installation key. |
| `organization_plugin_id` | UUID, required | The installation whose transition created this fact. |
| `plugin_version_id` | UUID, required | Exact release of that installation. |
| `wheel_digest` | text, required | Digest of the verified release artifact. |
| `layout_digest` | text, required | Digest of a canonical, ordered storage description. A release without managed tables has a known empty description. |
| `created_at` | timestamptz, required | Same organization change time as entry into `removing`. |
| `updated_at` | timestamptz, nullable | Always null for an unmodified fact. |

The primary key is `id`. Require a unique triple of organization, installation and release, a composite foreign key to the installation and a foreign key to the release. Both use NO ACTION on update and delete. Verify the plugin match in the action. Describe every column, index and constraint. A view of progress reads the current data. No progress value is written back. On finalization compare the complete scope set with the frozen history, including its selected release. Preserve the scope as technical evidence with the installation. A pre-existing failed Drop has no such scope.

The layout description binds the configured store identity, schema, owner, reviewed roles, tables, columns, keys, organization indexes and SDK structures. Keep it independent of physical row counts, plan estimates, process IDs, table statistics, object addresses and ordinary writes. Rebuild it deterministically from the pinned release and installed metadata after restart.

## Entity and resource boundaries

- Add `PluginRemovalScopeCoreEntity` in the core plugins model. It carries its own digests and therefore has a model entity. Link one required installation and one required plugin version using declared AOA relationships. Each endpoint can have zero or more scope records. Keep the two installation key components together in storage. Never substitute unverified raw IDs for model links.
- Reuse the installation, version, user and organization entities. Map version intervals to the corresponding entity with its history metadata. An interval has zero or one author account and an account can author many intervals. A system operation has no author. The installing organization user is a separate identity. A count is a read of the installation's removal status. Model that read explicitly, with a nullable remaining count and a distinct availability result. Zero requires a successful full read. A missing field on a partial entity must fail access.
- Keep registry reads, state updates and scope insertion on one `PluginRegistryStorage` connection under its transaction owner. Extend its declared entities and wrapper. Use the same physical store through installer credentials for privileged reads and batches. Return full or partially loaded entities. Put protocol fields in frozen action results. No driver rows, free-form SQL or per-field DTOs escape storage.
- The [installer inspection contract](contracts/admission.md#private-inspection) returns bounded organization-specific facts. Reference evidence uses the existing participant, admission and inventory model. New read entities must have a single meaning, a named domain, cardinalities, descriptions and dedicated files. Changes to existing classes are limited to operations used here.

## Storage owners and permissions

| Boundary | Owner and allowed operations |
| --- | --- |
| Core `organization` | Core owner. Resolve administrator, membership, display identity and change time with the established grants. The installer uses only the existing organization lock and history permissions. |
| Core `plugins` | Core owner. Core inserts the verified scopes with the versioned transition. Grant the installer SELECT on scopes and use its existing registry privileges to complete the lifecycle. No scope or registry table grant to plugin logins. Provide only a deployment-scoped identity read through the [SDK admission boundary](contracts/admission.md#enforcing-the-cutoff). No scope updates or deletes in application code. |
| Managed release schemas | `maxitor_installer` owns the physical layout. Use the exact reviewed schema per release. The installer alone runs organization-scoped cleanup. Web has no table access. A plugin retains its existing scoped runtime privileges and cannot inspect a peer's schema. |
| Events extension and references | The extension owns its delivery records. Each participant owns its reference records through the SDK. Use the approved interfaces for decisions. Only the removed installation's managed rows are deletion candidates. |
| Third-party stores and backups | No erase or restore authority in this workflow. The plugin owner manages external cleanup. Reference safety still applies to an affected participant outside the managed store. |

## Upgrading an installation

Register the snapshot in [the core builder](../../packages/maxitor/maxitor-core/schema/build.py), document order and grants in the [domain passport](../../packages/maxitor/maxitor-core/schema/plugins/README.md) and generate the next deployment SQL artifact after `0015_plugin_references.sql` using the package's existing build and migration convention. The current snapshot is authoritative. Keep historical SQL and checksums intact. No reverse migration or new revisions chain. Verify fresh build, offline parity and populated upgrade, including custom schema names, legacy failed rows and a previously switched release. A legacy `removing` row without evidence remains held for investigation. Never manufacture proof from an empty count.
