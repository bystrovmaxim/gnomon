# Activation, recovery and interfaces

[Plan](../plan.md) · [Protocol](operations.md) · FR-009–016 · SC-001, SC-004–008

## Selection and compatibility

Reuse the current [connection decision](../../../packages/maxitor/maxitor-core/maxitor/core/plugins/actions/resolve_plugin_connections_action.py), change preview and [controlled handover](../../../packages/maxitor/maxitor-core/maxitor/core/plugins/actions/controlled_handover_action.py). A matching release declaration establishes capability. A reviewed, currently enabled direct connection establishes eligibility. Member and object checks still apply to each operation. Recheck both directions at activation. Never authorize a write from the preview.

| Situation | New attachments | Existing records and recovery |
| --- | --- | --- |
| Optional provider absent | Unavailable. Independent work continues. | Preserve the consumer's original slot identities. |
| Both releases active and compatible | Available for each authorized use. | Resume authorized outstanding steps by original identity. |
| One side unavailable, disabled or access revoked | Reject fresh changes for the affected connection. Preserve independent work. | Keep local evidence and all protections. Service credentials cannot bypass revoked access. Allow a local removal under source authority and defer its release. |
| A required provider is needed by an enabled consumer | Preserve #142 refusal to disable the provider. | Resolve the required relationship separately. References grant no override of that rule. |
| A change would strand pending deliveries | Preserve the existing #143 decision. | Reference recovery never closes or skips an event position. |
| Compatible update or return to a compatible release | Resume only after verified transfer and fresh authorization. | Preserve the same logical installation and all generations. Refuse unsupported state or declaration loss. |
| Plugin or organization removal | Close affected admission for preflight. | Return a scoped refusal on live links, reservations, missing participant evidence or unfinished settlements. Physical removal remains in [#94](https://github.com/bystrovmaxim/gnomon/issues/94). |

Disablement alone neither removes objects nor cancels pending work. New release admission must detect a lost owner type or consumer obligation even for temporarily disabled installations. Block a destructive change when continuity cannot be proven. Do not add unconditional remote calls to normal workspace operations.

## Provision, migrate and restore

1. **Provision.** Validate the immutable wheel, declarations, SDK bindings and generated installer manifest. Deploy the owner and consumer sets selected by the release in the installer transaction. Verify expected tables, indexes and privileges. Mark prepared data held. Reject partial provisioning before activation. A new consumer cannot trigger DDL on an existing owner.
2. **Review.** Compute affected participants from reviewed declarations and the selected installations in the organization. Capture release IDs, wheel digests, authority periods and local admission epochs. For preflight ask only the affected backends for typed inventory, including inactive installations through an isolated maintenance run of their reviewed code. This run has no public write routes. Do not query foreign tables from plugin code.
3. **Quiesce.** Hold the affected installation and relevant source or target writes. Drain in-flight local transactions under the admission lock. During first adoption, older releases cannot check SDK admission. Stop routing affected writes, drain old workers and prevent further writes to the scoped data before taking the inventory. If that isolation cannot be guaranteed, abort the switch. Keep all unrelated organizations operating.
4. **Stage.** Use the existing same-plugin [copy path](../../../packages/maxitor/maxitor-core/maxitor/core/plugins/storage/plugin_registry_storage.py) only for proven identical layouts and an empty destination. For first adoption verify the entire common business layout and permit only the recognized additive SDK set. For compatible rollback stage a fresh copy of the current organization, including history, in a verified inactive destination. Back up an occupied destination before replacement. Refuse unrelated data or an unverified layout. Never expose old rows as current merely by selecting the former version.
5. **Backfill.** Under the hold, enumerate live targets through owner actions. Assign one lifetime to each currently published object. Exclude drafts, removed rows and historical copies. Each adopting consumer enumerates authoritative source slots via its domain action. Protect each exact use before serving it. An authenticated maintenance run may import only verified pre-existing uses from this held inventory. It cannot create a new business link. Keep the import identity stable across retries. Missing targets, conflicting slots and unmatched counts keep the affected data held.
6. **Compare and activate.** Compare full identities and states in both directions, including saved links, pending attempts, prior and current generations, receipts, closed lifetimes, slot versions, release obligations and per-organization history. Recheck the initial selection and all existing event and approval conditions under the final registry guard. Switch the installation once. Open admission only on the verified selection. Do not hold a core transaction over network calls.
7. **Recover.** Before selection changes, a failed attempt leaves the original installation authoritative. Reopen it only after verifying that staged effects are isolated or reconciled. If the selection changed but admission is still held, resume from the selected release and the maintenance identity. A mismatch never authorizes both writers. Reconcile an interrupted backfill using the same operation IDs. No automatic reverse DDL.

For separate stores, each participant provisions, stages and verifies its own data. Transfer only within the same plugin's storage boundary. No cross-plugin SQL or distributed transaction. The selected release and local holds are independently durable. Compare the live registry decision with the held epoch on restart before admitting writes.

Before restoring any one participant, quarantine affected writes and reads that would present unresolved links. Stop the old instance and invalidate outstanding authority for its previous activation. Start the restored instance held, even if its backup recorded an open state. Reconcile with current peers before readmission. A missing row in an old backup is insufficient to discard any protection. Recover from verified history or a consistent backup when evidence conflicts. Preserve the hold if proof cannot be reconstructed. A rollback of a Notes publication follows [the separate Notes rules](operations.md#notes-binding).

## Operator recovery

Use the existing organization administration session and writable tab. Require an explicit deployment-managed authorization for the affected organization, account and operation (`inspect`, `retry` or `repair`), checked in addition to current administrator membership. Default deny. Resolve this small policy as a declared resource, without introducing a general role manager. A platform installer, plugin service or read-only follower gains no intervention right. Operator policy is a proposed implementation choice.

The proposed core actions operate under `/api/v1/plugins/references`. The transport passes the authenticated actor and tab through the existing coordinator. The affected organization is independently validated. Expose no arbitrary backend selector.

| Request | Effect and result |
| --- | --- |
| `GET /operations` | Return an authorized, bounded page of unresolved work for one selected installation. Include safe state, scope, attempt time and last known result. Unavailability means unknown. |
| `POST /retry` | Re-evaluate current access and schedule an existing step with its original identity. Never replay a user's business edit. |
| `POST /repair` | Require a reviewed attempt ID, operation, exact generation, observed state and reason. Recheck authority, current selection and the consumer's terminal cancellation. The owner verifies and records the attempt and releases only the proven abandoned reservation. Return a conflict for stale, unverified or live uses. |

For repair, first inspect the recorded outcome at the exact source. Request re-delivery of its durable cancellation through the authenticated service path. Bind the action to the operator's review and reason. The owner checks the current reservation under lock and writes the decision and audit together. Persist a refusal even when there is no matching reservation. Recover a lost reply by attempt ID. An unreachable participant leaves repair pending or unavailable. Record access denials and transport failures in restricted operational logs without source content or credentials. Never offer force unlock.

## Inspecting a refusal

The owner includes an opaque `target_locator` in the authorized `409 reference_in_use` response. It identifies only the first blocked target lifetime in the owner's lock order, scoped to its organization and owner installation. It grants no authority. The refusal contains no source data or counts and requires no remote reads. The member can return to the draft immediately.

On request, `GET /api/v1/plugins/references/blockers?target_locator=…` uses the authenticated member's session and current organization. Core performs two bounded read stages through internal SDK handlers. No transaction spans a remote call.

1. The selected owner's `ReadReferenceCandidatesAction` checks the exact live target and the member's read permission. It returns only a bounded set of current blocking identities to core. An inaccessible, foreign or stale target yields the same opaque `404`.
2. For each addressed consumer, core batches just its candidates into `ReadReferenceSourceVisibilityAction`. The handler checks the declared use, exact target, source lifetime, slot and current attachment generation. It invokes the registered source read action as that member and returns only authorized display details.

Each handler requires a short-lived core credential scoped to its read purpose, member, organization, target, recipient installation, selected release, active period and exact request. Bind the second read to the verified source identities as well. Reject ordinary plugin credentials. Recheck membership and current selections before returning results. Discard stale responses before display. Omit unavailable, stale or unverifiable sources without revealing hidden counts, identities or reasons. Never accept a caller-supplied source list or require a reverse dependency.

## Opening a saved link

From Now, the consumer requests `GET targets/{type}/open?key=…&source=…&relation=…&lifetime=…` through the [gateway](operations.md#authority-and-transport). The owner checks current read permission and the exact live lifetime before returning a registered owner-relative `panel.path` and its `panel.query`. A reused key cannot open a different lifetime. A link grants no read access.

Use the existing [`useOpenPanel`](../../../packages/maxitor-panel/src/hooks.ts) with the verified owner's name. Notes supplies `/items/{item_id}/published` and the `note` query parameter. Published uses [`Bring`](../../../packages/maxitor-plugin-template/web/app/%5Borg%5D/notes/parts.tsx) to focus the visible `note:${id}` anchor. Keep core navigation unchanged. Verify that both links open the current published text after an edit and that revoked access prevents opening it.

## Design review

The [review record](../verification.md#design-review) covers the four approved flows on desktop and phone. Only the maintainer may approve each interactive desktop and phone mockup and any subsequent changes **before** implementation. Start each new private fixture with a mockup. Reuse one reviewed layout with the actual content of each variant. Include these states in the review.

- Consumer editing, target selection, two independent attachments, replacement, stale edit, removal, an unavailable provider, pending recovery and restored contact.
- Notes publication and rollback refused with the draft intact, separate blocker inspection with partial or unavailable details and a successful fresh attempt. Include opening a saved link from Now, focus on the published note and loss of read access.
- Existing plugin details and change review for active or inactive uses, retained protection and a blocked destructive change. Include operator inspection, retry, verification, refusal and audited completion. Keep the compact marketplace list unchanged.
- Show the agreed loading, empty and error states, long values, keyboard navigation, focus after refusal, narrow widths and read-only Follow behavior. A history view cannot mutate a historical target.

Use the existing Maxitor frame, `@maxitor/panel`, `@maxitor/tokens`, production tree marks and status disks. Check every named screen, nested frame, dialog and both viewport sizes. If the visual flow changes, return that change for approval. No production Tasks, Projects or Calendar plugin, global diagnostics panel or new removal wizard belongs to this issue.
