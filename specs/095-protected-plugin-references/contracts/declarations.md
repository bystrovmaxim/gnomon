# Plugin declarations and SDK contract

[Plan](../plan.md) · FR-001–004, FR-009–011, FR-016 · SC-001–002, SC-005, SC-008

This is the proposed contract for the first release. The excerpts show fields to merge into complete plugin passports. Existing backend, frontend, navigation, database and events sections still apply.

## Public types

An owner names each type it agrees to keep available while protected. The example extends [Notes](../../../packages/maxitor-plugin-template/src/maxitor_notes/maxitor-plugin.yaml).

```yaml
passport: 7
sdk: 2
requires:
  maxitor: ">=4.27,<5"
  node: ">=22"
references:
  version: 1
  targets: [note]
```

A consumer identifies a permitted use and its direct dependency. Each user's attachment gets its own slot at runtime.

```yaml
passport: 7
sdk: 2
requires:
  maxitor: ">=4.27,<5"
  node: ">=22"
dependencies:
  - id: io.github.bystrovmaxim.notes
    name: notes
    version: ">=0.22,<1"
    optional: true
references:
  version: 1
  uses:
    - owner: io.github.bystrovmaxim.notes
      target: note
      source: task
      relation: attachment
```

For the required Projects fixture, replace that dependency with the following entry. Declare `source: project` and `relation: brief` for its use. The fixture catalog must resolve the reviewed wheel locally.

```yaml
dependencies:
  - id: io.github.bystrovmaxim.notes
    version: ">=0.22,<1"
    source:
      pip: maxitor-plugin-template
```

For a third consumer, Calendar declares `source: calendar_entry` and `relation: supporting_note`. It requires no edit to the owner. A plugin may declare both roles. Neither side imports the other's code. The owner declares no consumer list.

## Admission

1. Keep passport 3–6 rules and defaults unchanged. Format 7 extends the closed format 6 contract with `references`. Its version is the integer 1. At least one of `targets` and `uses` must be present and nonempty when the section is present. Forbid unknown keys, empty entries, duplicate type names, duplicate use tuples, wildcards, self references and dependency aliases. Type, source and relation use the existing lowercase identifier grammar. Match the full owner passport ID, never the display title or short name alone.
2. Both opt-in roles require a backend and transactional plugin storage. Check for collisions with all SDK-owned tables and generated names. Reject missing or inconsistent owner registrations and unsupported SDK contracts. A dependency or public target alone cannot authorize a use. A source distribution requirement on the owner's Python package remains invalid.
3. Require `maxitor-plugin-sdk>=2.4,<3` for participants. Check the source metadata, reviewed wheel requirements and resolved runtime version, including the minor floor. Verify the installed handler inventory against declarations on startup before opening admission. Refuse a missing, duplicate or extra binding and keep the previous valid installation. Verify the plugin and core passport readers, actual runner image and shared event schema selection. Preserve the core's previous major support for existing plugins.
4. Run the same compatibility decision for SDK author checks, `maxitor plugin check`, marketplace review, installer preparation, preview, activation in either order and return to a previous release. Supply reviewed peer evidence to the CLI through a repeatable proposed `--reference-owner PATH` option pointing to a local wheel. Inspect metadata without importing plugin code or fetching absent owners. Missing peer evidence is distinct from malformed input.
5. Persist the [reviewed declarations](../data-model.md#core-declarations) in the existing release transaction. Recheck wheel digest, selected versions, direct connection, current grants and the two declarations before enabling reference operations. Extend the existing review proof to cover changes of effective use. Never infer authority from navigation, catalog presence or a cached availability response.

| Evidence | Decision |
| --- | --- |
| Missing, malformed or indirect dependency for a declared use | Reject the declaration at every check. Name the field and offending type. |
| Valid local document, owner evidence unavailable at author check | Report the unchecked use. An absent optional dependency may stay absent. The existing required dependency resolution still applies before activation. |
| Required owner absent, inactive or incompatible | Refuse the affected activation. Keep a working selection intact. |
| Optional owner absent, inactive or incompatible | The consumer can run. Leave affected uses inactive. Re-evaluate on either release change without downloading or enabling the owner. |
| Compatible active pair with a matching declaration | Admit only that use after all connection, member and object checks. A second undeclared relation fails. |
| A change would lose live protection, settlement evidence or the ability to interpret it | Block that destructive change under the [lifecycle rules](lifecycle.md). Temporary disablement retains the records. |

## Programming interface

Publish typed AOA actions, parameter and result models, connection wrappers and a backend gateway resource under `maxitor_plugin_sdk.references`. These are proposed public names. Frozen contracts expose typed decisions. Storage methods return complete or partially loaded entities. A normal call goes through `box.run` with declared dependencies and the caller's connections.

| Author | Integration point | Obligation |
| --- | --- | --- |
| Owner | Register a target type, its object access action and the SDK's owner routes | Resolve an exact live object under organization and member rights, open its lifetime on creation or restoration and close it with the shared guard on removal. |
| Owner | `GuardReferenceRemovalAction` with one or many observed lifetimes | Call in the same business transaction before an object becomes unavailable. On refusal roll back the whole operation. A check run separately from deletion is insufficient. |
| Owner | Register the read action for opening a saved target | Check the reader's current access and the exact live lifetime. Return a destination in a registered internal panel. The panel loads the object under its own access checks. |
| Owner | Bind the target read check for `ReadReferenceCandidatesAction` | Verify the reader and lifetime before returning bounded blocking identities to core under its scoped credential. |
| Consumer | `ResolveReferenceTargetAction` | Resolve the selection to a typed owner identity, public key and lifetime. Carry the observed lifetime through the save. |
| Consumer | [Open a saved link](lifecycle.md#opening-a-saved-link) | Check the reader's access to the source. Request the owner's destination for the saved target and lifetime. Never copy object content into the link. |
| Consumer | Register a source read action for [blocker details](lifecycle.md#inspecting-a-refusal) | `ReadReferenceSourceVisibilityAction` accepts only the core-authorized read for the exact organization, reader, target and blocking sources. Recheck current source access. Omit unverifiable details. This creates no reverse dependency. |
| Consumer | `AttachReferenceAction`, `ReplaceReferenceAction` and `DetachReferenceAction` | Supply a source, relation, slot, expected version and operation ID. Register the domain source access and write actions. The SDK coordinates intent, owner calls and recovery. The domain write participates in the local commit. |
| Consumer | `RemoveReferenceSourceAction` | Include all current slots and their release obligations in the same transaction as source deletion. |
| Both | SDK startup and shutdown registration | Register the local recovery action, typed operations, declared bindings and lifecycle checks. No plugin-specific worker, private messaging system or event subscription is required. |

A plugin author supplies domain actions and uses the common resource for the local transaction. An HTTP handler only translates a request. It cannot call a store, implement its own retries or supply an unverified organization. The SDK must make omissions visible in author diagnostics, startup checks and [integration examples](../quickstart.md). It cannot make arbitrary writes outside the declared owner actions safe.

Under the [owner routes](operations.md#proposed-request-and-result-contract), use `GET targets/{type}?key=…&source=…&relation=…` for selection and `GET targets/{type}/open?key=…&source=…&relation=…&lifetime=…` for navigation. Encode the opaque key as a query value. Opening requires read access, creates no reservation and cannot redirect an old link to a new object that reused its key.

### Storage and action contracts

Use one plugin resource per physical store, directly based on AOA's `PostgresStorage`. Bind the named SDK methods for the selected roles explicitly in the class body, following the [registry example](../../../packages/maxitor/maxitor-core/maxitor/core/plugins/storage/plugin_registry_storage.py#L70). For example, Notes binds `lock_mark = HandledEventsStorage.lock_mark` alongside the other receipt methods and the owner methods. Each method runs on the plugin resource's own connection. Do not inherit from SDK resources, introduce mixins, create a second manager or expose arbitrary SQL. The SDK imports no plugin code.

Declare the local resource with `@meta`, list the domain and participating SDK entities once in `@entities` and bind it to the plugin's actions through `@connection`. Give the resource its own `SqlStorageWrapper` subclass in a separate class-named file with `@meta` and the corresponding `@entities`. The manager's `get_wrapper_class()` returns this wrapper. The wrapper forwards named methods, returns `cls` from its own `get_wrapper_class()` and leaves transaction control to the outer action at every nesting depth. Verify the declared keys, bindings and graph against the assembled plugin.

Keep each action's frozen `Params` and `Result` in its action file. Put each standalone type, including the verified scope, in its own class-named file. Use `references/__init__.py` only for public exports. [Design rationale and compatibility checks](../research.md#9-how-can-a-plugin-share-sdk-methods-on-one-connection) cover existing receipt handling.

## Review evidence

The marketplace describes affected types and uses in the existing details or change review. Keep the compact listing unchanged. Declaration errors identify the consumer, owner, relationship and expected version to an authorized author or administrator. The ordinary SDK caller receives availability and the applicable result only. A denied operation must not expose a hidden installation. The maintainer must approve each [desktop and phone flow](lifecycle.md#design-review) before its implementation, including navigation and blocker details. No design approval is assumed.
