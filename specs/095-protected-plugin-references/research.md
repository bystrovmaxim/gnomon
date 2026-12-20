# Research · Protected plugin references

[Issue #140](https://github.com/bystrovmaxim/gnomon/issues/140) · [Agreed behavior](spec.md#clarifications) · Baseline `9d06bd6e` · 2026-12-20

This is a source review. Each decision below describes the proposed implementation. The [verification guide](quickstart.md) defines the experiments still to run.

## 1. How can both ends opt in safely?

**Decision.** Introduce plugin passport 7 for reference declarations. Keep the core passport at 2 and the plugin SDK major at 2. Propose SDK 2.4.0 and Maxitor 4.27.0 as the first releases supporting these declarations. Persist only reviewed type declarations with the release. Resolve the exact selected pair per organization, including the consumer's explicit permission to use each type.

**Rationale.** The [core passport](../../packages/maxitor/maxitor-core/maxitor/core/maxitor-core.yaml) reads 3–6. [Format 6](../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/schemas/plugin-passport-6.schema.json) is closed. [Dependency checks](../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/plugin_requirements.py) and [compatibility](../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/compat.py) contain format-specific branches. Carry forward optional edges, separate wheel checks and all event rules, including Notes' current format 5 event declarations. Absence of an optional owner is a normal disconnected state.

**Offline check.** Merge the [three declaration excerpts](contracts/declarations.md#public-types) into the current Notes and [optional fixture](../../packages/maxitor/maxitor-core/tests/events_host/fixtures/optional_observer/src/optional_observer/maxitor-plugin.yaml) shapes. With the passport number held at 6, all three reject `references` as an additional property. All three underlying shapes pass after removing just that property. This establishes the compatibility boundary. The proposed format 7 validator still needs implementation.

**Alternatives.** Widening an existing format changes its meaning for old validators. Deriving permission from a dependency would grant protection to existing integrations. Importing the owner's wheel couples releases and bypasses the marketplace.

## 2. Where can a deletion decision be atomic?

**Decision.** The owner maintains a durable row for each public object's lifetime. Reservation and removal serialize on that row and examine current protection in the same owner transaction. The source plugin records recoverable intent and saves its own link locally. No remote wait belongs inside either transaction.

**Rationale.** A query for a first reference can return an empty set. Locking only returned references cannot prevent a simultaneous first attachment. A stable target row exists before admission. [Core key validation](../../packages/maxitor/maxitor-core/maxitor/core/plugins/core_keys.py) explicitly rejects foreign plugin keys. Keep the reference methods independent of the events receiver. Both sets can [use the plugin's connection](#9-how-can-a-plugin-share-sdk-methods-on-one-connection).

**Alternatives.** A central registry introduces a second authority for deletion. A fan-out to consumers makes availability and latency depend on every participant. A notification cannot serialize deletion against a new save. A multi-database commit would make storage independence a deployment constraint.

## 3. How does installation remain independent of consumer count?

**Decision.** Ship one canonical SQLAlchemy Core snapshot for each SDK role. Extend the trusted installer composition path to deploy the appropriate objects once per prepared plugin schema. Reuse the existing organization prefix, version login and schema verification. Use a generated, checked installation manifest from the SDK snapshot for objects beyond plugin schema format 1.

**Rationale.** [Wheel inspection](../../packages/maxitor/maxitor-core/maxitor/core/plugins/wheel.py), [with_receipts](../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/plugin_schema.py) and the [DDL builder](../../packages/maxitor/maxitor-core/maxitor/core/plugins/ddl.py) already compose shared mechanics. Ordinary plugin tables receive history and organization keys. [Plugin schema 1](../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/schemas/plugin-schema-1.schema.json) cannot express the required conditional uniqueness, fixed state tables or per-table privileges. Keep the authoritative snapshot in one place. Installer input comes from the trusted Maxitor SDK. A plugin may never supply executable SQL.

**Alternatives.** Adding per-consumer columns, tables or triggers breaks independent adoption. Copying SQL into each plugin creates drift. Expanding the general plugin schema language is unnecessary here.

## 4. What counts as the same Notes object?

**Decision.** Attach to the current published note. Keep its target identity through text edits. Allocate a new lifetime on creation or reopening after removal. Reject an old observed lifetime even if the visible identifier is the same.

**Rationale.** [Notes storage](../../packages/maxitor-plugin-template/src/maxitor_notes/storage/notes_storage.py) writes a private draft in `delete_note`. Today `publish_notes` and `rollback_publication` own transactions. Their common write path can remove the live row and later reinsert the same ID with its original creation time. The removal set is known only after conflict choices or comparison with the requested revision. Preserve existing organization ordering and put the shared guard before the first destructive write.

**Alternatives.** Guarding the draft prevents private preparation and misses rollback. A guard in the HTTP adapter misses alternate callers. The note ID and creation date together still cannot distinguish these lifetimes.

## 5. How does the owner know who is calling?

**Decision.** Carry the member's current one-hop delegation through the existing proxy. Bind the reference operation and both installations to verified context. Use the selected consumer backend's organization service credential for settlement of an existing intent only. Keep inspection of a blocking source separate from refusal.

**Rationale.** The [proxy](../../packages/maxitor/maxitor-core/web/proxy.ts), [exchange](../../packages/maxitor/maxitor-core/maxitor/core/plugins/actions/exchange_token_action.py) and [runner guard](../../packages/maxitor/maxitor-core/maxitor/core/plugins/delegation_guard.py) verify a request and recheck access. [CheckDelegationAction](../../packages/maxitor/maxitor-core/maxitor/core/plugins/actions/check_delegation_action.py) currently returns a boolean. That alone cannot identify a durable source installation or bind a slot change. [ServiceTokenAction](../../packages/maxitor/maxitor-core/maxitor/core/plugins/actions/service_token_action.py) already has an organization-scoped mode distinct from the events writer. [Plugin responsibilities](../../docs/plugins/responsibilities.md) distinguish deployment privileges from intervention.

**Alternatives.** A caller-provided installation ID is untrusted. Keeping a member bearer for background work outlives the member's intent. A reverse dependency for details creates cycles. Core can ask an exact source to authorize the current reader for a separate inspection without granting the owner general access to it.

## 6. What proves that an interrupted link is safe to release?

**Decision.** Make final cancellation and a successful local save mutually exclusive outcomes of one recorded attempt. Retain exact generation receipts, including a cancellation received ahead of reservation. A restarted process may settle an authoritative outcome. It cannot make a new user edit. Preserve a hold when the original decision cannot be proven.

**Rationale.** Failure before reservation differs from losing the response to a successful commit. A delayed release after reattachment and a delayed reserve after cancellation are both possible. A slot version orders concurrent edits. A unique generation identifies one use. Neither alone identifies every retry. The [protocol](contracts/operations.md) covers the orderings.

**Alternatives.** Automatic expiry, deletion by an administrator's assertion or accepting absence in a restored copy as proof can remove a live protection. An unbounded retry loop hides these cases and consumes resources.

## 7. Where must a version switch stop?

**Decision.** Keep the installation ID through compatible switches. Close affected mutation admission, drain, compare authoritative inventories and stage the current organization's data. Refuse incomplete or incompatible transfers before changing selection. Preserve the existing checks for optional connections, grants and outstanding events.

**Rationale.** [ControlledHandoverAction](../../packages/maxitor/maxitor-core/maxitor/core/plugins/actions/controlled_handover_action.py) pauses a writer and reviews twice. [Registry storage](../../packages/maxitor/maxitor-core/maxitor/core/plugins/storage/plugin_registry_storage.py) currently copies matching layouts to an empty destination in one database. Those checks do not cover first adoption, an already populated fallback, ordinary reference writes or a one-sided restore. [The lifecycle contract](contracts/lifecycle.md) separates these cases.

**Alternatives.** Blindly selecting yesterday's schema loses subsequent operations. Relaxing the layout check for all plugins would weaken an unrelated guarantee. A generic marketplace update interface and the physical removal workflow in [#94](https://github.com/bystrovmaxim/gnomon/issues/94) stay outside #140.

## 8. How can the proof cover two real databases?

**Decision.** Keep real Notes and the core in database A. Exercise isolated consumers first in separate schemas in A and then with their own logins in B. Use the same wheels, owner, SDK provisioning and gateway. The split stand supplies the independent consumer connection privately.

**Rationale.** [Notes keys](../../packages/maxitor-plugin-template/src/maxitor_notes/foreign-keys.yaml) and member checks require core objects. [Runtime provisioning](../../packages/maxitor/maxitor-core/maxitor/core/plugins/storage/plugin_runtime_storage.py) currently derives the backend address from one configured database. The [existing exercise host](../../packages/maxitor/maxitor-core/tests/events_host/stand.py) can supply a local installation and events for Notes. Its [lightweight database helper](../../packages/maxitor/maxitor-core/tests/events_host/plugin_database.py) is insufficient for real privileges and lock ordering. Use private independently packaged consumers without core SQL imports. Prove the reference mechanism also works with delivery stopped.

**Alternatives.** Two schemas alone do not exercise loss of one database. Copying membership or adding a general remote database administrator would expand the product. Only the isolated harness needs to select the second database for these consumers.

## 9. How can a plugin share SDK methods on one connection?

**Decision.** Follow [PluginRegistryStorage](../../packages/maxitor/maxitor-core/maxitor/core/plugins/storage/plugin_registry_storage.py#L49) and the [resource rules](../../.specify/memory/constitution.md#L491). Declare `NotesStorage(PostgresStorage)` and explicitly bind the SDK's owner methods and the four receipt methods `lock_mark`, `advance`, `receipts` and `claim` in the class body. Shared methods take a `self` compatible with `PostgresStorage` and use its SQL primitives. They require no SDK instance, plugin import or shared mutable state. The plugin lists its entities and supplies a dedicated wrapper as specified in the [author contract](contracts/declarations.md#storage-and-action-contracts).

**Compatibility.** Today [NotesStorage](../../packages/maxitor-plugin-template/src/maxitor_notes/storage/notes_storage.py#L67) inherits [HandledEventsStorage](../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/events/handled_events_storage.py#L14). At the [receive boundary](../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/events/handled_events.py#L12), describe the required receipt and transaction methods with a structural type for static checking. Keep the same calls and accept existing subscribers. Pass the original resource directly. The type adds no runtime adapter or database interface inside the resource.

**Nested calls.** AOA's [ToolsBox](../../external/aoa/packages/aoa-action-machine/src/aoa/action_machine/runtime/tools_box.py#L201) wraps each supplied connection on every child call. Its [validator](../../external/aoa/packages/aoa-action-machine/src/aoa/action_machine/runtime/connection_validator.py#L103) checks connection keys and the resource base class. Verify the role-specific methods and entities at assembly and check the graph's declared resource bindings. Apply [rule 54](../../.specify/memory/constitution.md#L732) to the wrapper, verified scope and shared types. Keep action inputs and results with their action.

**Verification.** Pass the same connection through two nested calls. Refuse transaction control at both levels. Force failure after closing a lifetime and verify the outer rollback restores the lifetime and publication together. Move the [interruption fixture](../../packages/maxitor/maxitor-core/tests/events_host/fixtures/plugin.py#L24) to `NotesStorage.lock_mark` because replacing the SDK method after import no longer changes the method bound to Notes. Verify that the pause is reached and duplicate invitation delivery still counts once.

**Alternatives.** Inheriting SDK classes or sharing a wrapper mixin conflicts with rule 26. A second manager could commit independently of the publication. Generating bindings would add a build step for declarations the registry already expresses directly.
