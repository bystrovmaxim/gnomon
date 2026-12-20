# Operations · Protected references

[Plan](../plan.md) · [Identities and states](../data-model.md) · FR-003–011, FR-014–015 · SC-001, SC-003–005, SC-007

## Authority and transport

The SDK runs on a plugin backend. The browser invokes the consumer's business action. The consumer calls the owner through the documented [gateway](../../../docs/plugins/core-api.md#gateway) using the original credential. The proxy alone calls `/api/v1/gateway/exchange`. Reuse `CheckPluginCallerAction`, `ReadPluginAccessAction`, `ResolvePluginConnectionsAction` and `AuthorizeDelegationAction`. The owner's runner performs the normal delegation check before dispatch.

For the reserved path `/p/{owner}/api/{organization}/references/v1/`, extend the existing exchange with a typed, size-limited reference scope. The proxy derives the binding from the exact request, never from a forwarded identity header. Bind audience, method, validated path and exact encoded query, body fingerprint, purpose, current organization, source and owner installation IDs, selected releases and their active periods. Pass the same bounded request bytes through the proxy. Keep the original decision alongside a fingerprint of the immutable business input only. Exclude short-lived credentials and routing metadata so a legitimate retry can use a fresh delegation. Core checks the declared use and creates this scope. The recipient verifies the signed scope against the actual request and the currently selected version. The runner's existing boolean check remains necessary. An ordinary delegated request without reference scope cannot call these operations.

Keep the established issuer, audience and short expiry limits. The SDK validates the verified subject, role, organization, scope and endpoint before using trusted actor context. Reject a session cookie, a direct plugin bearer, a second delegation, a generic event credential or a different recipient on these routes. Ignore no unexpected body field. Never persist a bearer, service key or login cookie.

| Authority | Allowed operations | Required checks |
| --- | --- | --- |
| Member initiating a save | Resolve and reserve | Verify current membership, writable source and target-use rights, exact active direct dependency and declared use. Recheck the source and live writable tab before the local commit. Read-only Follow cannot mutate. |
| Selected consumer backend | Status, confirm, cancel and release for its own existing operation | Obtain its own organization service credential through `/api/v1/gateway/service-token`. Exchange once for the exact operation and evidence. A restart cannot reserve, choose another source, perform a user edit or bypass a rejected member write. |
| Reader opening a saved link | Resolve a panel destination | Check current source read access, the saved attachment, the active direct connection and the declared use. The owner verifies read access and the saved lifetime. This read creates no protection and requires no write permission. |
| Authorized reader inspecting a refusal | [Separate details of a blocker](lifecycle.md#inspecting-a-refusal) | Core verifies current target and source visibility through two scoped read stages. Only internal handlers receive these credentials. No direct reverse dependency. |
| Authorized operator | Inspect, retry or repair under [operator rules](lifecycle.md#operator-recovery) | Recheck the exact organization, intervention permission, original operation and evidence for each request. |

A consumer controls its own business truth. The trusted SDK obtains settlement evidence by reading the committed local outcome through a dedicated action. It sends the operation, attachment, source lifetime, resulting slot version and final outcome under that installation's authenticated service scope. Accept no browser claim of cancellation. A caller can settle only protections it owns. This boundary cannot attest to arbitrary business code that lies about its own records. Keep the owner safe against every other consumer and against stale or replayed evidence.

## Proposed request and result contract

All endpoints below are relative to the reserved owner path. Use frozen AOA parameters, explicit result types and generated schemas. Resolve requires current object access and returns an opaque lifetime. Settlement concerns this exact lifetime even if the public key has been reused. [Action parameters and results](declarations.md#storage-and-action-contracts) live with their action. The verified scope has its own class-named file.

| Method and suffix | Required data | Successful result |
| --- | --- | --- |
| `GET targets/{type}?key=…&source=…&relation=…` | Public type, public key, declared source type and relation | `200` with the visible target key, type and lifetime. No business content. |
| `GET targets/{type}/open?key=…&source=…&relation=…&lifetime=…` | Same fields plus the lifetime from the saved link | `200` with a registered owner-relative `panel.path` and `panel.query` for [opening the target](lifecycle.md#opening-a-saved-link). No external URL or object content. |
| `POST reserve` | Immutable attachment identity, operation ID and observed lifetime | `200` with the operation, generation and `reserved` decision. The reservation now protects the target. |
| `GET operations/{operation_id}/{generation}?step=…` | Exact own identity and step | `200` with recorded decision and current state. Absence never proves cancellation. |
| `POST confirm` | Reserved identity and verified saved outcome | `200` with confirmation of that generation, or its already terminal status. |
| `POST cancel` | Original operation, full generation identity and final cancellation proof | `200` with a terminal cancellation. Remember even a cancellation that precedes reservation. |
| `POST release` | Removal or replacement operation, old generation, originating operation and committed removal evidence | `200` with the released generation. Never release by public key alone. |

Pass the public key as one query value. For an illustrative declared use, selecting the key `team/7` sends `GET targets/task?key=team%2F7&source=calendar_entry&relation=attachment`. Encode once. Bind the exact encoded request through the proxy and runner. Check the decoded value once, preserving case and literal percent signs. Reject missing, duplicate or unexpected fields. Keep the [gateway's existing path rules](../../../packages/maxitor/maxitor-core/maxitor/core/plugins/actions/exchange_token_action.py#L81) intact.

Example reserve body after an authorized target selection. Installation and organization come from the gateway. The consumer generates and retains the UUIDs before its first attempt.

```json
{
  "operation_id": "00000000-0000-4000-8000-000000000021",
  "generation": "00000000-0000-4000-8000-000000000022",
  "target": {"type": "note", "key": "7", "lifetime": "00000000-0000-4000-8000-000000000007"},
  "source": {"type": "task", "key": "42", "lifetime": "00000000-0000-4000-8000-000000000042"},
  "relation": "attachment",
  "slot": {"id": "00000000-0000-4000-8000-000000000023", "key": "brief", "version": 0}
}
```

The numbers in this example are short public keys. The real Notes binding validates actual note UUIDs. A successful reservation returns the following shape.

```json
{"operation_id":"00000000-0000-4000-8000-000000000021","generation":"00000000-0000-4000-8000-000000000022","decision":"reserved","state":"reserved"}
```

Check authorization again before returning any retry result. An identical replay returns the original decision with the current state. A caller must never interpret a past decision as current permission. A changed operation body, target or slot under the same identity yields `409 reference_operation_conflict`. Invalid shape gives `422`. Authentication failure gives `401`, a known read-only write gives `403` and inaccessible objects or foreign organizations give the same opaque `404`. Invalidated delegation and upstream availability retain the gateway's existing refusal semantics.

## Local transaction boundaries

1. **Prepare at the consumer.** Resolve the live target through the member request. Require the exact lifetime the member chose. Lock the source and slot, verify access, slot version and operation identity, record the proposed attachment and recoverable intent, then commit. Reject a change of input for an existing identity. A repeat of the same intent reuses its generation. The old attachment remains current.
2. **Reserve at the owner.** Enter local admission and take the shared reservation and cancellation lock described below. Lock the lifetime and verify the exact accessible target. Read the decision again under lock. A final cancellation excludes reservation of that generation. Otherwise record the first reservation and its decision atomically. Do not wait for a consumer inside this transaction.
3. **Save at the consumer.** Recheck authority and writable tab, then in one transaction lock the source, slot and attempt in the agreed order. Require the current incarnation and the same slot version. A prepared attempt can become saved once. Commit the domain change, current attachment, incremented version and confirmation obligation together. On replacement retire the old use in that commit and record its exact release obligation. A losing writer returns `409 reference_slot_conflict` and cancels its own attempt only.
4. **Settle.** After local commit, send confirmation. A committed save remains protected while confirmation waits. For replacement, satisfy the [confirmation prerequisite](#replacing-a-link-before-confirmation) before releasing the previous use, even across owners. Persist acknowledgements independently. A lost reply cannot repeat the business write. Carry every earlier obligation forward until acknowledged.
5. **Cancel safely.** A failed save must first become terminally cancelled under the same lock used by the saver. If local commit is uncertain, read the durable operation before choosing. Report an unknown result as pending with the original operation ID. Never send a cancel for a saved use. The owner takes the same generation lock as reserve, even without a matching row. Record the final decision and cancel any matching reservation before replying. A saved or confirmed use cannot be cancelled.
6. **Detach or delete the source.** Lock the source before enumerating slots. Check current authority and retire each affected attachment locally, including release obligations, in the same transaction. Prevent pending writers from publishing a deleted source. The owner may be offline. Accepted release concerns only the original consumer, lifetime, slot and generation. A delayed confirmation cannot reopen it.

At the owner, reserve and cancel both acquire the same exclusive transaction-scoped `pg_advisory_xact_lock` derived from the organization, owner installation, consumer installation and generation. Exclude the step and operation from the lock key. A collision can only serialize work. Verify full identities against the stored evidence. If cancellation commits first, the late reservation cannot create a hold. If reservation commits first, proven cancellation retires that hold. An identical retry returns the recorded decision with the current state.

Take applicable owner locks in order of admission, Notes publication clock, generation, target lifetime and protection. Deletion skips generation locks. Lock all affected targets in sorted identity order before the first protection query. Use fresh statements after waiting under read committed isolation. At the consumer, take admission, source, sorted slots and operations in that order. Keep remote calls outside local transactions. Roll back the entire local attempt before a bounded retry on a serialization failure.

### Replacing a link before confirmation

Suppose B replaces A. While `confirm(B)` is pending, the user may replace B with C or clear the slot. Each commit keeps its own exact settlement steps. Process the later steps even while the earlier confirmation waits.

| Verified result for the exact generation B | May the consumer send `release(A)`? |
| --- | --- |
| Confirmed save of B | Yes, after durably recording the acknowledgement. |
| Owner reports terminal `released` and the consumer has both the committed save of B and its later removal or replacement | Yes. Mark the confirmation prerequisite satisfied under the original step identity. Keep B released. |
| Missing evidence, cancellation, another generation or an unverified response | No. Keep the obligation and reconcile. |

A terminal response never reopens B or changes the current slot. Retry each outstanding release against its own owner and generation. After all provable work settles, 7 → 8 → 9 protects only 9, and 7 → 8 → empty protects none of those uses.

## Removing a target

Under the owner's own transaction, lock all affected live lifetimes in deterministic order. Query the organization and target index for any reserved or confirmed use. A single hit refuses the entire destructive operation before changing history or drafts. Otherwise close admission on those lifetimes and perform the domain removal atomically. A missing expected lifetime is an integrity failure and blocks removal until verified. This covers soft deletion that hides an object, bulk removal and removal via a parent.

If reservation wins, the deletion sees its committed protection. If removal wins, reservation sees the closed lifetime and cannot attach to a later incarnation. Two reservations for distinct attachments may both succeed. A deletion never waits for a consumer or calls a details endpoint.

### Notes binding

- Preserve the private `DeleteNoteAction` and normal reads. The existing [publication](../../../packages/maxitor-plugin-template/src/maxitor_notes/actions/publish_notes_action.py) and [rollback](../../../packages/maxitor-plugin-template/src/maxitor_notes/actions/rollback_publication_action.py) actions own the outer transaction for the affected paths. Move the affected decisions out of [storage](../../../packages/maxitor-plugin-template/src/maxitor_notes/storage/notes_storage.py) into named aspects and declared reusable actions.
- Resolve normal draft conflicts using the existing choices. Determine actual removals after `give_up` or `overwrite`. For rollback compare current published IDs to the requested historical revision. Recheck all removals under the guard, even if the draft predates the link. No write for unchanged objects. Text edits keep the lifetime. First publication and restoration of a closed note open a fresh lifetime alongside the note.
- Preserve membership and item access, the organization clock and the existing version sequence. A refused change commits no draft cleanup, partial removal, history, event or revision. For an authorized refusal return `409` with `{"error":"reference_in_use","message":"This note is still in use.","target_locator":"r8Xg9W2"}`. The [locator](lifecycle.md#inspecting-a-refusal) addresses only the first blocked target in lock order. Include no source data or counts. A missing expected lifetime is an integrity failure and cannot supply a blocker locator. The same stable code applies to other object types. It cannot be bypassed by conflict overwrite. After the final release a new request is required.

## Recovery rules

| Point of interruption | Required result |
| --- | --- |
| No owner contact possible | Definite failure leaves edits and prior link untouched. No delayed automatic attachment. |
| Intent saved, reservation reply lost or caller disappears | Determine the local outcome. A recovery action may cancel an unfinished intent only after excluding a concurrent commit. Send final cancellation even if reservation was never acknowledged. |
| Consumer commit result unknown | Return a pending result with operation ID. Read that identity at the consumer. The owner's reservation alone cannot prove a consumer commit. A verified saved operation resumes settlement. A cancelled operation cannot save. |
| Confirm, cancel or release reply lost | Retry the same step. An existing decision is returned without changing any later attachment. |
| Removal of an intermediate attachment reaches the owner before confirmation | Apply the [terminal proof rule](#replacing-a-link-before-confirmation) and finish all eligible older releases after restart. |
| Old release arrives after reattachment | Acknowledge only its original generation. The replacement remains protected. |
| Permission, evidence or participant unavailable | Retain the hold. Resume after fresh authorization or verified [operator recovery](lifecycle.md#operator-recovery). Never expire a protection by age. |

Use one SDK recovery loop per participating backend, scheduled on startup and on due work. Claim a bounded batch of pending steps from due operations, commit each claim before transport, then compare the same attempt before marking a reply. Keep the claim ID and expiry on the step. Proposed defaults are 32 steps per batch and five retry delays of 1, 2, 4, 8 and 16 seconds. A claim may expire for scheduling only. After the budget, expose the unresolved status and resume on explicit retry, reconnection or a fresh verified recovery sweep. Do not run an unbounded request loop. Ensure a failed owner cannot starve unrelated due work. No event consumer, queue extension or retained user session is necessary.
