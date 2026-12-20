# Data model · Protected plugin references

[Specification](spec.md) · [Operations](contracts/operations.md) · [Release lifecycle](contracts/lifecycle.md)

## Ownership

Each participating release has one physical storage boundary. The installer provisions the SDK structures once per schema, using an owner set, a consumer set or their union. The same deployed version can serve several organizations. A new consumer adds no object, permission or configuration to the owner's schema.

| Boundary | Authoritative data | Access |
| --- | --- | --- |
| Core plugin registry, logical schema `plugins` | Reviewed release declarations, existing installation, release, connection and membership records | The installer inserts and reads declarations and their history. The core reads them for activation, member and service checks. Use existing lifecycle authority for selection. No plugin or events login can access these tables. |
| Owner release schema, e.g. Notes | Live business objects, target lifetimes, protections, owner decisions and repair attempts | The owner's version login may read its reference records, insert decisions, update lifetimes and protection state, append audit rows and read dictionaries. Only the installer provisions tables. |
| Consumer release schema | Business objects that hold links, source identities, slots, attachment generations and durable operations | Only this version's backend reads or writes these rows at runtime. Allow select, insert and the necessary state updates. A caller cannot write another installation's evidence. |
| Each participating schema | Local admission for migration, restore and handover | The runtime checks its own admission under lock. Only a trusted maintenance action can change it. No ordinary plugin route can reopen a closed installation. |

Use the physical name resolved by the installer, never a name supplied by an API client. Keep existing Notes permissions to its core membership dependencies. No plugin receives a grant on another plugin's schema. Exclude SDK tables from broad business table grants, including DELETE and dictionary writes. Grant only required operations to the version role. The deployment identity owns structure and controlled copy. It does not decide that a member may edit an object.

## Identities and cardinalities

| Term | Required identity and links |
| --- | --- |
| Installation | The pair `(organization_id, organization_plugin.id)` survives compatible switches and disabling. The core provides this identity. A version ID, activation period, schema, process, name and URL are transient. A fresh installation cannot claim the old one's work. |
| `reference_target` | One organization, owner installation, public type and stable public key for one lifetime. One owner has zero or more targets. A live target belongs to exactly one published object. Each reopening after closure has a fresh lifetime UUID. |
| `reference_source` | One organization, consumer installation, source type and public key for one source lifetime. A consumer has zero or more sources. Closing a source never makes its identity reusable. |
| `reference_slot` | Exactly one source, relation and stable slot key. A source has zero or more slots. A slot has zero or one saved attachment, plus zero or more historical or competing generations. A cleared slot keeps its version. |
| `reference_attachment` | One slot and one addressed target lifetime. Its UUID is the attachment generation. A fresh attach, including a reattachment to the same target, always gets a new UUID. |
| `protected_reference` | Each owner's record connects one target and one consumer attachment in the same organization. A target and a source each participate in zero or more references. The pair is unique per generation. This many-to-many link has its own state, so it is an entity. |
| `reference_operation` | Exactly one source slot and subject generation. Attach and replace name a proposed generation. Detach names the current one. Only replace has a second mandatory link to the previous generation. Each generation may appear in zero or more operations. |

The same number in another organization never matches. A source or target type is a stable public declaration, independent of the plugin's class names. The plugin supplies an opaque, nonempty ASCII key of up to 128 characters for each object and slot. Preserve the exact key through transport and storage. Never use it as a URL path segment. A slot is stable through reordering. It is never an array index inferred at deletion time.

## Snapshot conventions

The following lists are logical fields. Apply UUID `id` supplied by the writer, required `created_at` and nullable `updated_at` as the service fields of each record. Use one timestamp per local change. A null update time means never updated. A null end, close or acknowledgement time means that event has not occurred. Non-service fields are required except where identified below. The organization prefix is implicit in **every** tenant key, lookup, local FK, index and uniqueness constraint below. Dictionaries are immutable within a release and have no tenant data.

- Keep core definitions in `packages/maxitor/maxitor-core/schema/plugins/`. Add the next additive SQL deployment artifact after `0014` from the current snapshot. Preserve earlier migration content and checksums.
- Keep the SDK definition once under `packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/schema/references/`. Separate the model, resources and actions from the snapshot. Use SQLAlchemy Core, explicit names, one file per entity or view, one line per field, descriptions, explicit nullability, separate indexes, constraints and seed commands. Build tables, then keys and dependent objects. Maintain each domain README and an offline parity check. Only the compiler outside these files can render the trusted installation manifest.
- Each local reference uses a real association and, where both records live in the same store, a matching non-cascading FK. Cross-boundary identities are typed logical links resolved by an action. Never create placeholder local rows for foreign objects. Owner evidence keeps only the external identity needed to check a request. No third-party FK, join, credentials, title, body or serialized domain payload.
- Use the entity's lifecycle for state. Each `<entity>_states` snapshot has a text `state` key. Other fixed choices use `*_codes` and closed AOA dictionary entities. Include `is_obsolete` and service times for both. Declare values explicitly, with no defaults. Keep audit and decision rows append-only.

## Core declarations

Persist each declaration at wheel review with its release and corresponding half-open history. A rejected review leaves neither active nor historical rows. Declarations are global to the immutable release, so they have no tenant prefix.

| Table | Required fields and unique keys |
| --- | --- |
| `plugin_reference_targets` | `plugin_version_id` → one release, `target_type`, `contract_version`. Unique by release and type. |
| `plugin_reference_uses` | `plugin_version_id` → one consumer release, `owner_passport_id`, `target_type`, `source_type`, `relation`, `contract_version`. Unique by release, owner, type, source type and relation. Index the reverse lookup by owner passport. An absent optional owner has no local version FK. |

A release has zero or more declarations of each kind. Mirror the [optional dependency history](../../packages/maxitor/maxitor-core/schema/plugins/plugin_optional_dependency_versions.py) in `plugin_reference_target_versions` and `plugin_reference_use_versions`. No overlapping intervals or second open version. Persist no object IDs, slots, pending protections or member drafts in the registry.

## SDK storage at each owner

| Table | Required fields, links and invariants |
| --- | --- |
| `reference_targets` | `id` is the lifetime UUID. Store `owner_organization_plugin_id`, `target_type`, `target_key` and nullable `closed_at`. Unique live row on installation, type and key where `closed_at` is null. Keep the closed row. |
| `protected_references` | `reference_target_id` → one local lifetime. Verified external `consumer_organization_plugin_id`, `reference_source_id`, `source_type`, `source_key`, `reference_slot_id`, `relation`, `slot_key`, `reference_attachment_id` and originating `reference_operation_id`. Unique by consumer and generation. Store `protected_reference_state`. One index on target and state supports a bounded existence check for reserved or confirmed references. Index consumer and state for maintenance. |
| `reference_decisions` | Owner installation, consumer installation, operation UUID, generation, `reference_step_code`, immutable request fingerprint and `reference_outcome_code`. Unique by installation pair, operation, generation and step. A decision may precede a protection, so matching uses the request identity. A terminal cancellation also excludes later reservation of that generation. |
| `reference_repair_attempts` | Owner installation, consumer installation, requesting actor, scoped attempt ID, operation, generation, reason code, the bounded operator statement in `reason`, observed decision and outcome code. One row per evaluated attempt, including refused attempts, with the local decision time. An unavailable or invalid protection cannot require a matching row. |

A reserved reference may become confirmed, cancelled on proof, or released on evidence of a committed removal before confirmation. Confirmed references may only become released. Cancelled and released are terminal. A terminal decision may be the only owner record when cancellation precedes the reserve message. Do not recreate a blocker when replaying a successful past response.

Reserve and cancel take the same exclusive transaction-level advisory lock (`pg_advisory_xact_lock`) on the organization, owner installation, consumer installation and generation, even before any row exists. The key excludes the operation and step. Acquire applicable locks in order of admission, publication clock, generation, target lifetime and protection. Read the decision again in a fresh statement after acquiring the locks and verify the full identity before writing. Target deletion skips the generation lock and checks protections under the target lock.

## SDK storage at each consumer

| Table | Required fields, links and invariants |
| --- | --- |
| `reference_sources` | `consumer_organization_plugin_id`, `source_type`, `source_key` and nullable `closed_at`. Unique live source per installation, type and key. Keep the identity after business deletion for reconciliation. |
| `reference_slots` | `reference_source_id` → one local source, `relation`, `slot_key` and nonnegative `slot_version`. Unique by source, relation and slot key. Increment the version on each successful change, including removal. |
| `reference_attachments` | `reference_slot_id` → one local slot. Store the owner installation, `owner_passport_id` for discovery after a restart, type, target key and observed target lifetime. `reference_attachment_state` is proposed, current, abandoned or removed. Unique current attachment per slot. Enforce this with a partial unique index and keep an unconditional `UNIQUE (organization_id, reference_slot_id, id)` for all generations. Keep the exact target identity after a switch. |
| `reference_operations` | `id` is the operation UUID. `reference_slot_id`, `subject_reference_attachment_id` and nullable `previous_reference_attachment_id` reference the same slot's attachments through composite keys. The previous attachment is present only on replacement. Store `organization_code` for service renewal, action code, expected slot version, immutable request fingerprint, state, retry count, nullable next retry time and nullable last safe error code. Keep a nullable actor identity only for a verified member operation. Retain the resulting slot version for settlement even after subsequent edits. The resulting version is absent until the local save or removal commits. |
| `reference_steps` | One `reference_operation_id` → one operation, `reference_attachment_id` → one affected generation, step code and nullable acknowledgement time. Nullable claim ID and claim expiry are set together while a worker holds the step. A stale worker cannot clear a later claim. Unique by operation, generation and step. An operation has zero or more steps. Index outstanding work by due time on operations and missing acknowledgements on steps. |

Both foreign keys from `reference_operations` share the same organization and slot columns and use `ON DELETE NO ACTION` and `ON UPDATE NO ACTION`.

- `(organization_id, reference_slot_id, subject_reference_attachment_id)` → `reference_attachments (organization_id, reference_slot_id, id)`. Every operation requires a subject.
- `(organization_id, reference_slot_id, previous_reference_attachment_id)` → `reference_attachments (organization_id, reference_slot_id, id)`. A replacement requires a previous generation distinct from the subject. Every other operation requires a null previous generation.

A slot update, associated business change and durable settlement obligations commit together. A source deletion records one removal per occupied slot in that local transaction. Discovery verifies the organization UUID and both installation UUIDs before replay. Routing fields never grant access. Each competing attempt has its own candidate generation. An operation moves from prepared to saved or cancelled under lock. A saved outcome cannot be cancelled. A cancelled outcome cannot save. Completion is derived from acknowledgements and retains the underlying outcome. Retry exhaustion changes scheduling only.

Use `reserve`, `confirm`, `release` and `cancel` as durable step codes. Release after replacement names the old generation and its original owner. An operation ID identifies a single immutable request within the consumer installation. Reusing it for different input fails before changing the slot.

When B replaces A, record completion of `confirm(B)` before sending `release(A)`. Accept the owner's confirmation of B or its verified terminal `released` response for that exact generation with durable consumer evidence that B was saved and subsequently removed. The latter satisfies the prerequisite without reopening B. Cancellation or missing evidence cannot satisfy it. Retain every earlier obligation until individually acknowledged, even across further replacements.

## Local admission and reconciliation

Each participating store has one `reference_admissions` record per participating installation in its organization. It records the installation, a monotonically changing admission epoch, the open or held state and a nullable maintenance operation ID present only while held. Both roles share that record when combined. Use a shared admission lock for affected writes and an exclusive lock to close admission. Independent objects must not contend on an exclusive installation lock during normal use. A prepared store starts held. Recovery verifies the selected release, current epoch and authoritative inventory before reopening it.

Keep terminal identities and receipts for this release. The protocol permits a delayed message after a restart or restore. No time-based deletion can yet distinguish it safely. Measure the resulting footprint in the large run. A future retention policy would need evidence that a generation cannot return.

## Resource boundaries

- Model each new core record in a class-named file. Store local links through `AssociationOne` and inverse collections through `AssociationMany`. Expose both attachment roles separately. Optional links require explicit absence. No scalar alias stands in for a model relationship.
- Each plugin's concrete resource inherits AOA `PostgresStorage` directly and explicitly binds the SDK methods required for its roles alongside its domain methods. Notes binds receipt and owner methods on the same resource. Use no intermediate base, mixin or inner store adapter.
- Define the resource and its own `SqlStorageWrapper` subclass in separate class-named files with `@meta` and `@entities` for the entities each serves. The resource returns its wrapper from `get_wrapper_class()`. The wrapper returns its own class and forwards the declared methods over the same connection at every nesting depth. Only the outer action may open, begin, commit, roll back or close. An independent request uses its own resource from the pool.
- Use entity reads, including partial loads for inventory and conflict summaries. Keep SQL field lists explicit. Resources perform reads, locks and writes. Actions decide permission, lifetime, conflict, recovery and transitions. No SQL result, cursor, row tuple or mutable application state crosses the action boundary.
- [The verification guide](quickstart.md) covers role-specific privileges, shared tenant keys, association direction, lifecycle parity, missing fields, concurrent writers, both wrappers and replays on clean and upgraded stores.
