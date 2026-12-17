# From recording to acknowledgement

[Plan](../plan.md) · [Contracts](declarations.md) · [Credentials](authority.md) · [Storage and cleanup](../data-model.md)

## One example

```mermaid
sequenceDiagram
    participant N as Notes
    participant J as Shared SDK
    participant C as Core and events
    participant W as Delivery worker
    participant L as Event Log
    N->>J: Log item creation and rename through AOA
    J->>C: Submit with verified writer identity
    C->>C: Validate and commit in private PostgreSQL
    C-->>J: Confirm each committed id
    J-->>N: Finish logging
    W->>L: Position 1, mark 1, item added
    L->>L: Save receipt and Payments together
    L--xW: Reply lost
    W->>L: Same position 1, mark 1, same event id
    L-->>W: Already handled
    W->>L: Position 2, mark 2, item renamed
    L-->>W: Saved Payments to Billing once
```

This example isolates two Notes events in an approved journal. Event Log receives every validated field of each. The full [organization walkthrough](../quickstart.md#inspect-the-organization-journal) includes other sources.

The diagram shows successful submission and later subscriber delivery. The logger waits for the core for up to one second per fact. Separate writers can submit concurrently. The subscriber queue sequence is authoritative even when writing clocks differ.

## Recording in the SDK

Use a common passport-driven machine factory for the template, core web including extension actions, installer, plugin runner and events worker. Preserve injected test machines. Share one lifecycle-owned writer per process. Every process retains AOA's ordinary `LogCoordinator` and configured sinks. When the extension is active, attach `MaxitorEventLogger` as a `BaseLogger` to all managed writers, including plugins with no public sends. Subscribe to the full supported channel and level set and filter typed organization facts using the verified catalog. Exclude transport and rendering telemetry. Report incomplete capture on legacy releases. Disabled installations keep ordinary logging.

1. The author declares a typed domain event and `@emits`, then writes it once through `box.info`, `box.warning` or `box.critical`. Filter the concrete event, channel and level together inside the logger after broad AOA filtering. Require one actual channel and level for a published fact. Do not multiply a multi-bit subscription mask into duplicate deliveries.
2. Read the verified organization from the action context. The Notes address contains a code. Bind the stable organization id with the verified address context during admission to the action, before logging, without a network lookup in the logger. For a core action outside an organization address use only its declared organization field. Omit an unscoped record. Use only the declared event fields and system metadata for an ordinary offer. Outside public offers, send the declared plugin fields when present. Core events outside offers use metadata alone. A fact matching both paths uses one source id and one submission. Keep action context, state, parameters, rendered templates, tokens, codes, secrets and unmasked email out of delivery. Reject a schema or value violating the publication contract.
3. Assign the UUIDv7 and UTC `written_at` once. A single SDK sender posts to the authenticated service in process order. Hold at most 1,024 unconfirmed requests and 8 MiB of canonical JSON per process. Reject any one record above 1 MiB. Report overload and possible loss through an independent sink. Keep ordinary AOA logging enabled.
4. Wait up to one second for the core's reply. On timeout signal uncertainty and leave the request with the live sender. Use an ordered batch of up to 100 records, retire only a contiguous prefix of matching decisions, renew credentials and retry transient failures with backoff. Preserve ids, timestamps, content and release identity. A process exit discards uncommitted work still in memory.
5. The core verifies the caller and each record, then invokes the approved `events-accept` binding. Only the extension's PostgreSQL resource can modify `ext_events.event_submissions`. Its transaction commits the permanent acceptance and every projected copy, or a refusal with no body. A duplicate sees the original decision. A failed commit is retryable. The SDK has no file queue, per-plugin outbox or database connection for submissions.

An event becomes durable when PostgreSQL commits the intake transaction. Business storage commits independently. A writer that dies between saving a change and reaching this boundary can lose the notification. Logging before a business rollback can leave a committed event. A declared reversal is an independent fact, ordered with other writes of that process. State this timing for every offered example.

## Upgrading a writer

For an active writer, prepare the target and have the installer request a pause for one organization on the old release. Keep that release enabled and its sender authenticated throughout the wait. Block new work that can emit events for the affected installation, including background work and incoming receiver calls. Finish in-flight operations and submit their records. The pause must cover the last possible submission and remain in force until the switch succeeds or aborts.

The SDK checks pending requests for this release and organization. Keep submitting in order with the original writer identity, ids and times. Require a confirmed `accepted` or terminal `refused` outcome for each affected record. A terminal refusal retains the diagnostic and notification required by FR-009. Missing replies and temporary failures stay pending. A detected loss prevents certification. Subscriber processing can continue later.

Use a private authenticated completion check scoped to the organization, source release and current switch attempt. Reject stale replies and changes of sender generation. A health sample or zero queue depth cannot prove completion. Keep other organizations writable and preserve contiguous confirmation of mixed batches. Other organizations can still have outstanding events.

Follow the [handover lock order](../data-model.md#changing-the-active-version). If the [installer deadline](operations.md#operator-settings) expires or completion cannot be verified, cancel the switch and resume the original installation with retries intact. The replacement has no local queue to inherit. Previously committed facts remain in PostgreSQL.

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

For a plugin fact with fields outside public offers, send `fields` under the same catalog validation. For a fieldless type or an older metadata-only sender, accept `"metadata_only": true` without `fields`. Validate the writer, scope and catalog even in this form. A combination offered for ordinary delivery requires a complete validated record. Reject undeclared names, extra fields on a metadata record, and attempts to downgrade invalid ordinary submissions. A metadata-only record never reaches ordinary subscribers.

The same reply covers an authenticated retry of an accepted identity. The caller learns no subscriber identities or counts. Verify the batch envelope, service identity and capacity before issuing record decisions. Use strict typed record models with bounded nested JSON values, then validate each event against its writer's schema independently. Isolate a malformed identified record from its valid neighbors.

| Result | Sender behavior |
| --- | --- |
| `200`, one ordered result per id, `accepted` | Advance over this record, including an accepted duplicate and an event with no recipients. |
| `200`, `refused` with a stable reason such as `unknown_organization`, `writer_disabled` or `undeclared_event` | Confirm only this terminal record, notify the operator without the payload and continue. An unavailable registry cannot produce this answer. |
| Batch too large or rate exceeded, `429` | Raise a limit alarm. Reduce the batch size or respect the retry delay. Keep unsent positions in order. No partial acceptance under a rejected limit decision. |
| Expired credentials, unusable request framing, timeout, lost connection, unavailable registry or missing results | Retain unconfirmed work. Refresh credentials or repair framing as appropriate and alert on persistent failure. Never infer final refusal from an absent reply. |

The phase 4 receipt confirms the routing transaction. Serialize competing submissions of an identity. Return an existing committed decision before reassessing mutable eligibility. Validate the authenticated writer release and the record's organization, type, channel, level and fields. For a new event keep the shared lifecycle guard through acceptance.

1. Call [`enabled-plugins`](authority.md#core-reads) with the verified organization and writer. The core returns ordinary candidates and an independent journal decision. Retry an unavailable read without committing an empty acceptance.
2. Use `version-events` for the verified writer and candidate releases. The `events` extension matches ordinary subscriptions against offered combinations by name, channel and level. Check the original writing time against each subscriber's current period and collect all matches for a shared receiver. Apply the [input selection rule](declarations.md#compatibility-decisions) once per ordinary subscriber. Store the selected envelope kind and its fields together at the original queue position. Reuse both on retries.
3. Evaluate the [journal grant](organization-journal.md) even without ordinary matches. Require the writer, journal installation and grant periods to cover the writing time. Forward the validated plugin field object without filtering by plugin, event name or public offer. Keep core journal entries metadata-only.
4. Allocate sequence numbers in stable queue-key order and commit the submission, permanent event identity and all eligible copies in one extension transaction. Clear staged content in that transaction. No matching subscriber means zero stored payload copies. A later subscription cannot resurrect an accepted id.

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

For a plugin include its complete `fields` object when supplied. Its keys cannot override envelope metadata. Recheck grant validity under the same guard before delivery and honor the authorization period across retries.

The SDK performs these steps for a database-backed subscriber using the [plugin's own tables](../data-model.md#plugin-results).

1. Authorize the delivery and validate its identity and bounds (`1 <= acknowledged_mark <= position`) before consulting subscriber state. A stale credential or invalid envelope cannot advance the mark or obtain a duplicate acknowledgement.
2. In the subscriber's transaction, create the organization's `event_receipt_marks` row if absent and lock it before reading `saved_mark`. Use the same lock across all of the plugin's receivers for that organization. Persist `max(saved_mark, acknowledged_mark)` and retire only receipts strictly below that value.
3. If `position < saved_mark`, skip the handler and leave the retired receipt absent. Otherwise check the id and position together. An exact repeat needs no further work. Reject a conflicting id or position. For a new delivery, including one at `position == saved_mark`, claim the receipt and apply the effect once.
4. Commit the mark, cleanup, receipt and effect together. On failure roll back all four. After commit return `200` with the original id, for example `{"id":"019b76da-a800-7001-8000-000000000025","received":true}`, including for a repeat or a retired position. Treat missing, malformed or mismatched replies as failures. The storage-free fixture owns its effect and duplicate checks.

Wait at most 30 seconds per call. Retry failures with increasing delay, starting at one second and doubling to a maximum of 3,600 seconds. A timeout ends the wait without advancing the head. The original receiver attempt can still finish. Only the current owner may advance the matching head, even if a late reply arrives. Other queues proceed. A worker lost after the receiver committed releases the head lock. Another worker sends the same identity and position. A successful reply or an explicit [administrator skip](operations.md#intervention) advances the contiguous mark. A repeated call cannot duplicate the effect even if a reply has been missing for weeks.

A committed skip ends retries for that position even when the receiver is offline. It sends no cancellation to the plugin. The worker discards late replies for the skipped position. The subscriber learns the new mark from a subsequent delivery. Until then a request already sent may still apply its effect once under the SDK transaction rules. After the subscriber saves a higher mark, a delayed request for the earlier position is acknowledged without applying the effect.
