# From recording to acknowledgement

[Plan](../plan.md) · [Contracts](declarations.md) · [Credentials](authority.md) · [Storage and cleanup](../data-model.md)

## One example

```mermaid
sequenceDiagram
    participant N as Notes
    participant J as Notes journal
    participant C as Core and events
    participant W as Delivery worker
    participant L as Event Log
    N->>J: Add Payments, then rename to Billing
    J-->>N: Confirm each local flush
    J->>C: Submit two records with writer identity
    C->>C: Validate and commit each id with its eligible copies
    C-->>J: Two accepted ids
    W->>L: Position 1, mark 1, item added
    L->>L: Save receipt and Payments together
    L--xW: Reply lost
    W->>L: Same position 1, mark 1, same event id
    L-->>W: Already handled
    W->>L: Position 2, mark 2, item renamed
    L-->>W: Saved Payments to Billing once
```

This example isolates two Notes events in an approved journal. Event Log receives a safe summary of each. The full [organization walkthrough](../quickstart.md#inspect-the-organization-journal) includes other sources.

The two local flushes are the writer's wait. The diagram shows one possible batch. Arrivals from separate writer processes follow acceptance order. The queue sequence is authoritative even when writing clocks differ.

## Recording in the SDK

Use a common passport-driven machine factory for the template, core web including extension actions, installer, plugin runner and events worker. Preserve injected test machines. Share one lifecycle-owned writer per process. Every process retains AOA's ordinary `LogCoordinator` and configured sinks. When the extension is active, attach `MaxitorEventLogger` as a `BaseLogger` to all managed writers, including plugins with no public sends. Subscribe to the full supported channel and level set and filter typed organization facts using the verified catalog. Exclude transport and rendering telemetry. Report incomplete capture on legacy releases. Disabled installations keep ordinary logging.

1. The author declares a typed domain event and `@emits`, then writes it once through `box.info`, `box.warning` or `box.critical`. Filter the concrete event, channel and level together inside the logger after broad AOA filtering. Require one actual channel and level for a published fact. Do not multiply a multi-bit subscription mask into duplicate deliveries.
2. Read the verified organization from the action context. The Notes address contains a code. Bind the stable organization id with the verified address context during admission to the action, before logging, without a network lookup in the logger. For a core action outside an organization address use only its declared organization field. Omit an unscoped record. Use only the declared event fields and system metadata for an ordinary offer. For an eligible combination outside public offers, keep the identity and routing metadata only. A fact matching both paths uses one source id and one local record. Keep action context, state, parameters, rendered templates, tokens, codes, secrets and unmasked email out of delivery. Reject a schema or value violating the publication contract.
3. Assign the UUIDv7 and `written_at` once. Append a length-delimited, checksummed record in a locked private segment, in recording order. Group writes for a few milliseconds and perform writes and syncs off the event loop. Resolve each waiting call only after its group reaches disk or a reported write failure. Emit the failure locally through an independent sink, publish the alarm separately and avoid recursive event logging.
4. Require `MAXITOR_EVENTS_SPOOL_DIR` for an active sender. Use private 0700 directories and 0600 files on a persistent volume unique to a deployment and writer release. Mount it only into the corresponding backend, writable by its runtime user. Sync the directory on creation of a segment. Rotate at `MAXITOR_EVENTS_SEGMENT_BYTES` and on orderly stop. Never recycle the container's temporary directory as a spool.
5. One sender advances contiguous confirmed offsets in segment order for each process stream. Drain abandoned segments under exclusive ownership, never a live peer's segment. Only ship synced records. On recovery truncate and report a torn final record. Preserve earlier complete records. Isolate suspected interior corruption and alarm instead of stepping past unknown bytes. Persist a confirmed prefix safely or replay from an earlier offset. Delete only closed, entirely confirmed segments. Replay preserves the event id, fields, timestamp and source identity.

The durable boundary leaves two explicit failure windows. A writer that commits and then dies before its line can lose the notification. A line before a failed transaction can survive the transaction. A declared reversal is an independent fact, ordered with other writes of that process. The platform never synthesizes or pairs it. State this timing for every offered example.

## Upgrading a writer

For an active writer, prepare the target and have the installer request a pause for one organization on the old release. Keep that release enabled and its sender authenticated throughout the wait. Block new work that can emit events for the affected installation, including background work and incoming receiver calls. Finish in-flight operations and flush their records. The pause must cover the last possible append and remain in force until the switch succeeds or aborts.

The SDK checks every writer stream for this release and organization, including recovered segments. Capture the final offsets after flushing. Keep sending in order with the original writer identity, ids and times. Renew credentials as usual. Require a confirmed `accepted` or terminal `refused` outcome for each affected record through those offsets. A terminal refusal retains the diagnostic and notification required by FR-009. Missing replies and temporary failures stay pending. An accepted duplicate satisfies the same record. Subscriber processing can continue later.

Use a private, authenticated completion check scoped to the organization, source release and current switch attempt. Reject stale replies and changes of sender generation. Return status without exposing spool contents or granting the installer access to the files. A health sample or zero queue depth cannot prove completion. Keep other organizations writable and preserve the normal contiguous retirement rule for mixed segments. Do not require the entire shared process to become idle.

Follow the [handover lock order](../data-model.md#changing-the-active-version). If the [installer deadline](operations.md#operator-settings) expires or completion cannot be verified, cancel the switch and resume the original installation with retries intact. Never transfer a spool to a different release. Replacement of a container running the same release still uses normal recovery.

## Submission

`POST /api/v1/events/accept` is a service-only core operation. An authenticated writer submits ordered records. A representative single rename follows. The request has no writer override or destination.

```json
{
  "records": [{
    "id": "019b76da-a800-7001-8000-000000000025",
    "organization_id": "00000000-0000-4000-8000-000000000001",
    "written_at": "2026-01-01T00:00:00.000000Z",
    "event": "ItemRenamedEvent",
    "channel": "business",
    "level": "info",
    "fields": {
      "item_id": "00000000-0000-4000-8000-000000000007",
      "old_title": "Payments",
      "new_title": "Billing"
    }
  }]
}
```

```json
{"results":[{"id":"019b76da-a800-7001-8000-000000000025","status":"accepted"}]}
```

For a fact outside public offers, use `"metadata_only": true` with the same record metadata and omit `fields`. Validate the writer, scope and catalog even in this form. A combination offered for ordinary delivery requires a complete validated record. Reject undeclared names, extra fields on a metadata record, and attempts to downgrade invalid ordinary submissions. A metadata-only record never reaches ordinary subscribers.

The same reply covers an authenticated retry of an accepted identity. The caller learns no subscriber identities or counts. Verify the batch envelope, service identity and capacity before issuing record decisions. Use strict typed record models with bounded nested JSON values, then validate each event against its writer's schema independently. Isolate a malformed identified record from its valid neighbors.

| Result | Sender behavior |
| --- | --- |
| `200`, one ordered result per id, `accepted` | Advance over this record, including an accepted duplicate and an event with no recipients. |
| `200`, `refused` with a stable reason such as `unknown_organization`, `writer_disabled` or `undeclared_event` | Confirm only this terminal record, notify the operator without the payload and continue. An unavailable registry cannot produce this answer. |
| Batch too large or rate exceeded, `429` | Raise a limit alarm. Reduce the batch size or respect the retry delay. Keep unsent positions in order. No partial acceptance under a rejected limit decision. |
| Expired credentials, unusable request framing, timeout, lost connection, unavailable registry or missing results | Retain unconfirmed work. Refresh credentials or repair framing as appropriate and alert on persistent failure. Never infer final refusal from an absent reply. |

Serialize competing submissions of an identity. Query an existing decision before reassessing mutable eligibility. Validate the authenticated writer release and the record's organization, type, channel, level and fields. For a new event keep the shared lifecycle guard through acceptance.

1. Call [`enabled-plugins`](authority.md#core-reads) with the verified organization and writer. The core returns ordinary candidates and an independent journal decision. Retry an unavailable read without committing an empty acceptance.
2. Use `version-events` for the verified writer and candidate releases. The `events` extension matches ordinary subscriptions against offered combinations by name, channel and level. Check the original writing time against each subscriber's current period and collect all matches for a shared receiver. Apply the [input selection rule](declarations.md#compatibility-decisions) once per ordinary subscriber. Store the selected envelope kind and its fields together at the original queue position. Reuse both on retries.
3. Evaluate the [journal grant](organization-journal.md) even without ordinary matches. Require the writer, journal installation and grant periods to cover the writing time. Derive approved Notes details only from a validated offered record. Keep private fields out of the single journal summary.
4. Allocate sequence numbers in stable queue-key order and commit one event id and all eligible copies in one extension transaction. No matching subscriber means zero stored payload copies. A later subscription cannot resurrect an accepted id.

## Receiver and retries

The worker takes only a due head using `FOR UPDATE SKIP LOCKED`. Recheck the current period and target under the shared lifecycle guard before dispatch. Hold exclusive ownership of that head through the bounded call. Do not hold the organization's ordinary change-time lock or the append counter. For a retry of a compatible release, resolve its current receiver for the original event. Never reroute to a different subscriber.

Send one event to the internal plugin path `/p/<name>/api/<organization>` followed by the declared receiver path, using the [delivery credential](authority.md#issuance-and-verification). For ordinary subscribers such as the Notes observer fixture below, use an immutable declared `ReceivedEvent[E]` or `ReceivedAnyEvent` as the action input. Both forms carry `envelope_kind` in the delivery metadata. Bind `named` to `ReceivedEvent[E]` and `any` to `ReceivedAnyEvent`. The worker sends the stored choice. The SDK selects the declared input by that value even when the field sets coincide. Reject unknown or unsupported kinds. The typed form validates against the named writer contract. The wildcard form keeps the name and original typed JSON values, without accepting arbitrary action fields.

```json
{
  "id": "019b76da-a800-7001-8000-000000000025",
  "writer": "io.github.bystrovmaxim.notes",
  "channel": "business",
  "level": "info",
  "written_at": "2026-01-01T00:00:00.000000Z",
  "envelope_kind": "named",
  "position": 2,
  "acknowledged_mark": 2,
  "event": "ItemRenamedEvent",
  "fields": {
    "item_id": "00000000-0000-4000-8000-000000000007",
    "old_title": "Payments",
    "new_title": "Billing"
  }
}
```

For `event_log`, dispatch only a `JournalEvent` to `/p/event_log/api/atlas/events/organization`. For example, the core invitation also goes to Notes under its own ordinary subscription, while the journal receives this metadata. Its queue position is independent of the Notes queue.

```json
{
  "id": "019b76da-a800-7001-8000-000000000023",
  "writer": "core",
  "event": "InvitationAcceptedEvent",
  "channel": "business",
  "level": "info",
  "written_at": "2026-01-01T14:03:14.000000Z",
  "position": 1,
  "acknowledged_mark": 1
}
```

Use optional `detail` only for the approved Notes item projection. Do not copy `fields` into this envelope. Recheck grant validity under the same guard before delivery and honor the authorization period across retries.

The SDK performs these steps for a database-backed subscriber using the [plugin's own tables](../data-model.md#plugin-results).

1. Authorize the delivery and validate its identity and bounds (`1 <= acknowledged_mark <= position`) before consulting subscriber state. A stale credential or invalid envelope cannot advance the mark or obtain a duplicate acknowledgement.
2. In the subscriber's transaction, create the organization's `event_receipt_marks` row if absent and lock it before reading `saved_mark`. Use the same lock across all of the plugin's receivers for that organization. Persist `max(saved_mark, acknowledged_mark)` and retire only receipts strictly below that value.
3. If `position < saved_mark`, skip the handler and leave the retired receipt absent. Otherwise check the id and position together. An exact repeat needs no further work. Reject a conflicting id or position. For a new delivery, including one at `position == saved_mark`, claim the receipt and apply the effect once.
4. Commit the mark, cleanup, receipt and effect together. On failure roll back all four. After commit return `200` with the original id, for example `{"id":"019b76da-a800-7001-8000-000000000025","received":true}`, including for a repeat or a retired position. Treat missing, malformed or mismatched replies as failures. The storage-free fixture owns its effect and duplicate checks.

Wait at most 30 seconds per call. Retry failures with increasing delay, starting at one second and doubling to a maximum of 3,600 seconds. A timeout ends the wait without advancing the head. The original receiver attempt can still finish. Only the current owner may advance the matching head, even if a late reply arrives. Other queues proceed. A worker lost after the receiver committed releases the head lock. Another worker sends the same identity and position. A successful reply or an explicit [administrator skip](operations.md#intervention) advances the contiguous mark. A repeated call cannot duplicate the effect even if a reply has been missing for weeks.

A committed skip ends retries for that position even when the receiver is offline. It sends no cancellation to the plugin. The worker discards late replies for the skipped position. The subscriber learns the new mark from a subsequent delivery. Until then a request already sent may still apply its effect once under the SDK transaction rules. After the subscriber saves a higher mark, a delayed request for the earlier position is acknowledged without applying the effect.
