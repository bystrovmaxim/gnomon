# Data model · Optional event coverage

[Specification and ownership](spec.md#data-ownership-and-access) · [Research](research.md) · [Delivery rules](contracts/delivery.md)

## Boundaries and cardinality

| Relationship | Required links and meaning |
| --- | --- |
| Reviewed release → declarations | A release owns zero or more direct optional dependencies. Each belongs to exactly one release. It names a package ID, short name and range. There may be no provider installation or catalog entry. Preserve the required dependency table separately. |
| Release → subscription | Zero or more ordered subscriptions per release. One source, one receiver and three filters per subscription. A dependency has zero or more subscriptions. Resolve an optional rule to exactly one direct declaration by release and full writer ID. Core uses its own identity. |
| Rule → filter entries | A wildcard dimension has zero explicit children. Otherwise the dimension has one or more distinct values. Keep the existing names and channel/level links. One explicit list is one compatibility decision. |
| Offered event → combinations | One release owns each event type. Zero or more public channel/level pairs belong to it. A type with no public offer cannot satisfy an explicit name. Never synthesize a pair across offers. |
| Organization → installations | At most one selected installation per package in an organization. Each period below has one mandatory subscriber and one mandatory provider. Both identify installations of different plugins in that organization. Either installation may participate in zero or many periods in each direction. |
| Rules ↔ effective matches | A compatible rule can cover many concrete offers. Several active rules can cover the same input of the same action. This is a computed relationship. Collapse equal coverage before writing periods. |
| Submission → acceptance → deliveries | One terminal decision per event ID. An accepted identity has exactly one acceptance and zero or more copies. At most one copy per subscriber queue. Each copy has one acceptance, one queue and optionally one opaque coverage identity. |
| Subscriber → queue → head | At most one queue for a subscriber package in an organization across all sources, installs and releases. One append counter, one acknowledgement boundary and zero or more ordered positions. A position has at most one terminal resolution. Only a manual skip has a skip record. |
| Subscriber → receipt | Existing SDK receipts and the organization mark belong to the subscriber's own storage. Each handled event has at most one live receipt there. A retired receipt below the mark cannot run again. |

## Existing release evidence

Reuse `plugin_optional_dependencies`, `plugin_event_subscriptions`, `plugin_event_names`, `plugin_event_channels`, `plugin_event_levels`, `plugin_event_types` and `plugin_event_offers` with their current histories. Preserve ordinal, receiver schema, event payload schema, package identity and release digest on reconstruction. Use the full reviewed passport to validate grouping. No new rule flag or editable subscription table.

Current status is a projection of the declared rule, the proposed or live selection, the actual public contract, the #142 decision, applicable authority and any recorded revocation. It is not stored as a second dependency graph. Pages, process health and an administrator's catalog visibility are independent inputs to presentation.

## Registry intervals

Add `plugin_event_periods` to the configured `plugins` snapshot. A row **is** a historical interval of continuous coverage. It is never reused for a second activation. Keep it separate from `organization_plugin_versions`, which records selection and the whole enabled lifetime. Earlier installations have no optional deliveries to backfill.

| Field | Type and rule |
| --- | --- |
| `id` | UUID primary key assigned by the lifecycle action before insertion. No database default. |
| `organization_id` | UUID, required. Organization shared by the two installation keys. |
| `subscriber_organization_plugin_id`, `provider_organization_plugin_id` | Required UUIDs. Each forms a composite FK with `organization_id` to `organization_plugin(organization_id, id)`. Reject identical endpoints. No cascades. |
| `channel_code`, `level_code` | Required text references to the registry's existing dictionaries. |
| `event_name` | Required canonical local event name, scoped by the provider. |
| `full_input` | Required boolean. True for the reviewed event-name wildcard envelope. False for the named projection. A wildcard on channel or level alone never selects full input. |
| `started_at` | Required UTC timestamptz. Inclusive time at which this effective match became eligible. |
| `ended_at` | UTC timestamptz. NULL only for an open interval. Exclusive upper bound when closed. |
| `revoked_at` | UTC timestamptz. NULL unless the core confirmed involuntary loss. When present equals `ended_at`. Only the core may set it. |
| `reconciled_at` | UTC timestamptz. Set by the core after durable acknowledgement of the selective closure. NULL means no such acknowledgement. Only revoked rows with this field NULL need recovery. |
| `created_at`, `updated_at` | Required creation instant, then nullable last change. NULL until the first update. Use one action-supplied time per change. |

Enforce one open row and no intersecting half-open intervals per organization, subscriber, provider, event, channel, level and input kind. Use the registry's existing exclusion convention and full timestamp precision. Index open matches by organization and provider, reverse lookups by subscriber and unfinished revocations separately. Use the organization lifecycle clock for strict ordering even on rapid disable and re-enable. Give every table, field, constraint purpose and index a description. Keep history through logical removal. Physical removal belongs to #94.

Under [rules 7 and 23](../../.specify/memory/constitution.md) the role prefixes apply only to the installation keys. Both FKs reuse exactly one `organization_id`. Enforce `subscriber_organization_plugin_id <> provider_organization_plugin_id` and reject a self-dependency during admission. Confirmed [cardinalities](spec.md#review-decisions-2026-12-20) are as follows.

| Period link | Columns on the period | Inverse on `OrganizationPluginCoreEntity` |
| --- | --- | --- |
| `subscriber` · required `AssociationOne` | `(organization_id, subscriber_organization_plugin_id)` | `periods_as_subscriber` · `AssociationMany`, zero or more |
| `provider` · required `AssociationOne` | `(organization_id, provider_organization_plugin_id)` | `periods_as_provider` · `AssociationMany`, zero or more |

The local dictionary links for channel and level are required `AssociationOne` values with `NoInverse()`. Neither installation FK crosses a plugin storage boundary.

### Updating coverage

1. Under the organization guard, evaluate both endpoints of each changed edge, including inbound consumers. Resolve actual eligible rules before enumerating distinct public offers. Compute the intended set of concrete matches. A newly available event selected by a wildcard begins when that event first qualifies.
2. Keep the same period ID and start for surviving authorized matches. Renumbering rules or replacing a compatible release does not reset a period. A receiver path alone is not a period key. Recheck the approved receiver and its input on each switch. Removing one equivalent rule preserves the other.
3. An overlap may authorize both a named and a full projection. Track the starts independently. For a new event consider only kinds already authorized at its writing time, then apply the existing wildcard preference. Produce one position. A newer full grant cannot expose more fields from an older event. A queued named input remains named if its approved branch still accepts it.
4. Insert one fresh row for each newly eligible match. Close only vanished matches after the pending guard succeeds. A gap creates a new ID even when the same release returns. A confirmed revocation closes the exact open IDs immediately and records the recovery obligation. A repeated notification for an old ID cannot close its replacement. Reopening requires a fresh core-confirmed grant for the revoked scope.
5. Commit the selection, its existing history and the interval delta in one registry transaction. An uncommitted proposal, a rejected change, a failed copy, catalog publication or an unavailable process cannot change intervals. A genuine end of the subscriber period also closes its open intervals and retains #95's whole-period resolution.

### Permission changes

- **Dependency kind.** Derive the original basis from the accepted source and its evidence. An ordinary plugin delivery with an optional period ID is optional. A required plugin delivery has no such ID. Keep core and journal paths separate. A required ↔ optional replacement loses the old basis even at the same path. Count the affected unresolved positions before either switch. Never add, remove or exchange an ID on an accepted copy.
- **Start of the new basis.** Entering optional mode opens fresh periods only for eligible matches. Entering required mode keeps the #95 delivery format. Use the reviewed installation history and dependency declarations in the existing batched period read to bound eligibility by the latest switch into required mode for this pair. Preserve this bound across compatible releases. Apply it to original writing time at intake without changing the subscriber's `enabled_since`. Unchanged required links keep their existing starts.
- **Authority.** The core validates a trusted lifecycle decision against the exact organization, installations, authorized match and current period under the exclusive guard. Persist the loss and its reconciliation obligation together. A revoked last period prevents implicit reopening during recomputation. A fresh grant must identify the latest revoked period and pass current selection, approval and contract checks. Create one successor at the new authorization time. A replay, an obsolete decision or a lookup failure cannot create a successor or close a different period.
- **Order.** Under the same guard order selective loss and whole-period ending by the core's committed transitions. Before a whole-period closure in the extension, settle outstanding earlier losses for the old subscriber lifetime by their original IDs. If that work cannot complete, retain it for recovery before closing the remainder. A prior whole-period ending leaves no open match to revoke. Never overwrite a terminal reason.

## Extension records

Keep `ext_events.event_submissions`, `event_acceptances`, queue keys, partitions, receipts and journal generations. Extend the partitioned [event_deliveries snapshot](../../packages/maxitor-extension-events/schema/events/event_deliveries.py) and matching model.

| Field or dictionary | Meaning |
| --- | --- |
| `optional_period_id` | Nullable UUID copied from core only for optional deliveries. An opaque external identity, with no SQL relationship or access to the registry. NULL for all earlier, required, core and journal copies. Mutually exclusive with `grant_generation`. |
| `attempt_id` | Nullable UUID assigned for each actual dispatch awaiting settlement. NULL when no attempt is outstanding. Clear on retry scheduling or resolution. A lost worker can leave an uncertain ID. A new owner must replace it under the head lock. |
| `last_failed_delivery_at` | Nullable UTC timestamptz. Records a failed or timed-out send. NULL while there is no evidence of such an attempt. Lookup failures and pre-dispatch unavailability alone never authorize a skip. |
| `resolution_code` | Add `revoked` to `ResolutionEnumEntity`, its dictionary and the allowed values constraint. Use display text “Access revoked”. Require an optional period for this outcome. Preserve `delivered`, `skipped` and `ineligible`. |
| Existing facts | Keep `enabled_since` for the subscriber lifetime and `grant_generation` for the journal. Preserve writer/release, original body, receiver, envelope kind, event ID, writing time, acceptance day and position. Pending means resolution and resolution time are both NULL. |

Index unresolved optional deliveries by queue, period and position. A terminal row has no current attempt. An automatic revocation leaves no manual skip or actor. Count the actual resolved rows grouped by source during the normal retention window. Cleanup retains permanent acceptance and skip decisions. The core keeps its interval history independently of payload retention.

The queue head equals the smallest unresolved position, or the append counter when none remain. For positions 41–43, closing 42 leaves the mark at 41. Completing 41 advances to 43. Never derive the mark from the largest closed position. Enforce forward movement and the existing separate append lock.

## AOA and privileges

- Model the interval as `PluginEventPeriodCoreEntity` in its own file in `datamodel/plugins/`. Keep the installation entity and its lifecycle in `organization_plugin_core_entity.py` and the delivery entity in `event_delivery_core_entity.py` in their respective domains (rules 16 and 54). Preserve existing import paths with one definition per class. Use two named installation associations with distinct inverse collections and dictionary associations. Model scalar identities across private boundaries as external values. Extend `EventDeliveryCoreEntity` and the existing resolution dictionary in `EventsDomain`. Return loaded or partial entities with documented descriptions and explicit relation loading.
- Bind `PluginRegistryStorage` under the caller's core or installer role and pass `PluginRegistryStorageWrapper` to nested actions. Declare each returned entity on its manager and wrapper. Add `EventsStorageWrapper` on the private store's existing connection. Both `get_wrapper_class()` implementations on the private side return `EventsStorageWrapper`. Its named operations delegate to the owner. Nested callers cannot open, begin, commit, roll back or close the connection, including through the owner's transaction helper. Verify this at two nesting depths, on success and rollback.
- Keep shared admission in `CheckEventInventoryAction` and the comparison of proposed coverage with pending work in `CheckPendingEventsAction` in the core. The latter requests a read-only result from the extension's `InspectPendingAction`. Private bodies stay in the extension. Use frozen inputs and results, declared `@depends` and `box` calls. Put the decisions specific to one caller in its own aspects. Storage only reads, locks and writes.
- Change the release inventory read shared by `PluginsStorage` and `PluginRegistryStorage` to assemble `PluginVersionCoreEntity` instances with the plugin, required and optional dependencies, event types, offers, subscriptions and selected filters loaded as needed. Read explicit fields. Use `Entity.partial(...)` for partial reads. A missing load must raise. Return modeled links and dictionary values, including on nested reads. Keep driver rows and intermediate JSON inside the resource. Construct SDK comparison inputs from entities at the action boundary. Apply the same rule to setup and the event directory.
- `maxitor_core` owns the registry. `maxitor_installer` receives only the interval reads, creation and planned end writes needed for validated selection transitions. Restrict writes to those columns and transitions. Keep revocation and reconciliation fields core-only. Never grant access to raw approval history. Existing platform and organization roles and [attempt-scoped approval evidence](../093-optional-plugin-dependencies/data-model.md#approval-checks-during-installation) stay in force.
- The installer owns the private extension schema and ledger. `ext_events` owns its tables. The core passes scoped facts through the existing private binding. No core, installer or plugin query reads private payloads. No new cross-plugin FK, table grant or plugin database requirement. The packaged test subscriber uses its own role for the counter, receipt and mark in a single transaction.

## Deployment and parity

Use the current SQLAlchemy snapshots, domain READMEs and offline builders as the source of structure. Generate the next deployment SQL through the existing core plugins and extension migration loaders (baseline `0013` and `0003` respectively). No revision chain or reverse migration. Keep applied filenames and bytes immutable. Separate the frozen historical SQL validation from current snapshot generation so rebuilding current DDL cannot rewrite the earlier extension scripts.

Compare a clean database with an upgraded, populated baseline. Check the actual parent and old and new daily partitions, dictionary rows, descriptions, nullability, grants, indexes and constraints. Update the resolution check on the parent without guessing a generated constraint name. Keep earlier approval periods, submissions, queue counters, pending IDs, marks and effects unchanged. Preserve skip eligibility for demonstrable historical send failures using existing error evidence. Ambiguous old rows must first fail a real retry. Test a failed deployment and a resumed application of the same verified inputs. Reject an older binding that cannot interpret active optional subscriptions or a newer ledger. Restore from a verified backup if restoration is necessary.

## Verification boundaries

Use the standalone and mixed releases of one test observer in isolated installations. The standalone release needs no provider wheel to validate. The mixed release has one queue and one receipt mark per organization for core, an optional source and a separate required writer. Both use the production contract and their own local counter. The format 5 control remains unchanged. [Focused checks](quickstart.md#focused-checks) cover each affected test file. The [browser proof](quickstart.md#browser-proof) runs on the isolated marketplace stand with separate evidence.
