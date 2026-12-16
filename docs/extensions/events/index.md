# Recording organization events

Maxitor 4.23.0 can accept typed organization events from the core and plugins using SDK 2. The administrator installs the separate [events extension](../../../packages/maxitor-extension-events/README.md) once. A plugin can send events even if it has no database.

There are two confirmations. `accepted` tells the writer that PostgreSQL recorded the decision and every matching queue entry. Later, each subscriber confirms its own result with `received`. A plugin can be offline between the two. The [Event Log plugin](../../../packages/maxitor-plugin-event-log/README.md) shows saved entries on the existing Now scale.

## Send an event from a plugin

Start with the [Notes backend](../../../packages/maxitor-plugin-template/src/maxitor_notes/app.py). It verifies the live adapter against the event contract in its wheel. The process uses one [EventMachine](../../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/events/machine.py) for the lifetime of the application. The runner supplies the gateway URL, version service key and writer deployment identity to a backend with verified capture support. A plugin author supplies no queue, credentials for the extension or separate worker.

1. Define a typed [event](../../../packages/maxitor-plugin-template/src/maxitor_notes/events.py) in your domain. Declare the event, channel and level on the emitting action with `@emits`. Rebuild the graph and package the plugin with its contract.
2. Resolve the organization id through the verified request and membership check. A URL code alone cannot supply that id. For a core action outside an organization address the reviewed event must carry its organization explicitly.
3. Emit the event once at the point where the business change has succeeded. [AddItemAction](../../../packages/maxitor-plugin-template/src/maxitor_notes/actions/add_item_action.py) logs after the item transaction commits. Inside that action the essential call is

```python
from maxitor_plugin_sdk.events.event_record import organization_scope

with organization_scope(organization_id):
    await box.info(Channel.business, "Item added", ItemAddedEvent(item_id=item_id, title=params.title))
```

[RenameItemAction](../../../packages/maxitor-plugin-template/src/maxitor_notes/actions/rename_item_action.py) emits only when the title changes. Renaming Payments to Billing twice produces one rename. Changing Billing back to Payments creates a new fact with a new id. An event does not undo the item transaction.

## What leaves the plugin

The logger selects the concrete event, channel and level against the reviewed wheel. It assigns one UUIDv7 and one UTC writing time. It ignores unscoped events and keeps ordinary logging active even when the extension is absent.

For a journal-only event, declare the type in the domain and the action's `@emits`, then call `box.info` after the change with the same verified organization binding. Leave the type out of `events.sends`. SDK 2.1 includes the type in the catalog and sends the fields defined by the plugin, even without a public offer. Ordinary subscribers cannot select it. The [Notes actions](../../../packages/maxitor-plugin-template/README.md) use this path when someone adds, edits or deletes a note, discards a draft change, publishes a revision or restores a publication. Of those six events, `NoteEditedEvent` supplies the editor and note identifiers. The other five have no fields. A repeat that leaves the draft unchanged creates no entry.

The [Notes 0.21.0 passport](../../../packages/maxitor-plugin-template/src/maxitor_notes/maxitor-plugin.yaml) offers creation and rename events on `business/info`. The following example shows the SDK request to `POST /api/v1/events/accept` after a member creates an item.

```json
{
  "records": [{
    "id": "019b76da-a800-7001-8000-000000000025",
    "organization_id": "8119384a-b112-4c29-a563-d728537cb19d",
    "written_at": "2026-01-01T00:00:00.000000Z",
    "event": "ItemAddedEvent",
    "channel": "business",
    "level": "info",
    "fields": {
      "item_id": "aa4ab336-dcc8-40a0-a59f-8312f7467a6b",
      "title": "Payments"
    }
  }]
}
```

A rename sends `item_id`, `old_title` and `new_title`. The [task fixture](../../../packages/maxitor/maxitor-core/tests/events_host/fixtures/task_source/app.py) sends `task_id` even though it has no public offers. A fieldless event outside the offers sends `metadata_only: true`. The SDK and core validate the declared shape, reject sensitive values and mask email addresses. The rendered log message, action parameters and state stay out of the record. A writer cannot choose recipients.

## Follow the receipt

The SDK exchanges its existing service key for a short-lived credential through `POST /api/v1/gateway/service-token` with `aud` set to `maxitor`. The core derives the writer and version from that credential. Browser sessions cannot submit events.

[SubmitEventsAction](../../../packages/maxitor/maxitor-core/maxitor/core/actions/submit_events_action.py) checks the active binding, writer, batch, organization, type and allowed fields. The approved operation calls [AcceptEventsAction](../../../packages/maxitor-extension-events/src/maxitor_events/actions/accept_events_action.py). Its [storage resource](../../../packages/maxitor-extension-events/src/maxitor_events/storage/events_storage.py) uses the private `ext_events` schema and pool in the installation's PostgreSQL database. A successful reply for the example is

```json
{"results":[{"id":"019b76da-a800-7001-8000-000000000025","status":"accepted"}]}
```

| Outcome | Observable behavior |
| --- | --- |
| PostgreSQL commits and the response is lost | The SDK retries the original id. The saved decision wins, including on concurrent retries. |
| One organization in a batch is unknown | That id receives `refused` with `unknown_organization`. The refusal has no event body. Later valid records continue. |
| PostgreSQL fails at commit | The API returns 503. The live SDK retries and records an independent alarm. |
| A reply takes longer than one second | The logging call stops waiting. The live sender keeps the request pending. |
| The process dies before the intake commit | The business change can remain without a recorded event. A committed submission survives process replacement. |

The SDK limits each process to 1,024 outstanding requests and 8 MiB of canonical JSON, whichever is reached first. A record can be at most 1 MiB. Overload raises an alarm and prevents a false confirmation during handover. These limits cover memory held for retries. Durable storage belongs to PostgreSQL.

## Choose the recipients

Every event keeps its original writing time. The core looks up the enabled installations in that organization for each new id. No caller can supply a list of recipients. The extension uses two private operations under the same organization lifecycle lock.

1. `enabled-plugins` finds the authenticated writer and direct subscribers, their active versions and the start of each uninterrupted period of operation. It returns the journal approval separately.
2. `version-events` reads the reviewed contract for that source event and the matching subscriptions of each eligible release. The scope expires with the decision.

The [routing action](../../../packages/maxitor-extension-events/src/maxitor_events/actions/route_event_action.py) matches the event name, channel and level as one combination. A plugin can subscribe to the core and to its declared direct dependencies. Two matching rules for the same receiver produce one copy. The event-name wildcard `events: any` preserves all validated public fields. A wildcard on just the channel or level keeps the named input. A named input drops optional additions outside its reviewed schema. The [declaration guide](../../../specs/091-plugin-events/contracts/declarations.md) covers compatibility and overlapping receivers.

For example, a subscriber enabled at 10:00 can receive an event written exactly at 10:00. A continuous upgrade at 10:05 preserves that start. If an administrator disables it and enables it again at 10:20, a fact written at 10:15 stays out of its queue even if the sender retries at 10:25. Each installation change waits for current decisions in the same organization.

### The independent organization journal

An organization administrator must separately approve the exact Event Log release. The writer, journal installation and current approval must all cover the writing time. A new installation or a new grant cannot import earlier events. Approval covers the fields of all enabled plugins, including future writers and types without public offers. Review that scope before you approve a wheel.

The [journal action](../../../packages/maxitor-extension-events/src/maxitor_events/actions/project_journal_event_action.py) copies the verified source, event name, channel, level, writing time and delivery identifiers. It places every supplied plugin field under `fields`. The plugin chooses those fields in its event type. A nested `writer` or `id` stays there and cannot override the source or delivery id. Core events such as an accepted invitation expose metadata alone. The grant generation stays in private storage.

### Read a saved event on Now

[Event Log 1.3.0](../../../packages/maxitor-plugin-event-log/src/maxitor_event_log/maxitor-plugin.yaml) depends on the events extension. It can start with only core events. Each plugin enabled later joins the source set automatically. If an active writer cannot capture events, the page names the gap. An ordinary plugin that only needs Notes can instead declare the [two direct subscriptions](../../../packages/maxitor/maxitor-core/tests/events_host/fixtures/notes_observer/maxitor-plugin.yaml).

1. Open Settings → Plugins → Marketplace → Event Log → Install. Check **Event sources** and expand **Technical details** to verify the wheel digest. Review the scope, select the permission checkbox and choose **Approve and install**. Organization administrators can open the journal while the release and its grant remain active.
2. Accept an invitation, add an item titled **Payments**, rename it to **Billing** and close a task in the example writer. The journal shows four entries with the newest first. The invitation entry carries no invitee data.
3. On **Now**, choose a time after the journal saved the addition and before it saved the rename. At that moment the list contains only the addition of Payments and the invitation. Reloading the address shows the same two entries. Returning to Now shows all four. Redelivery of a previously recorded id adds no row.
4. Withdraw approval. The core closes the page and refuses stale proofs. A new grant starts a new delivery period. Events written during the gap are excluded.

Event Log displays the action, source and local time. Open a row to see the event name, writer, channel, level, id, UTC timestamps and every supplied field, including nested objects and lists. A new plugin can add a field without changing the extension or the journal.

### Identify an edit in Notes

In Notes, add a note to **Billing** and edit its draft. The [edit action](../../../packages/maxitor-plugin-template/src/maxitor_notes/actions/edit_note_action.py) records the editor from the authenticated account and the item from storage. For example, a **Note edited** row can show **Alex · Billing · #368012af**. Its details include the full identifiers.

```json
{
  "editor_name": "Alex",
  "editor_id": "35aecb79-2aa9-4cc5-a42e-a905682adb28",
  "item_title": "Billing",
  "item_id": "aa4ab336-dcc8-40a0-a59f-8312f7467a6b",
  "note_id": "368012af-77aa-4374-9ffe-fe33b546dc83"
}
```

The stable `note_id` distinguishes two notes in the same item. The name and item title reflect the edit time. If the member had no name, the row shows the account id. Notes leaves out draft text, comments and revision content. An unchanged save emits no event. Earlier entries retain only the data they originally contained.

When designing your own event, include only values that an authorized organization administrator may read later. Omitting `events.sends` prevents ordinary subscriptions. The approved journal still receives the plugin fields. Keep private content out of the type entirely.

The [receiver](../../../packages/maxitor-plugin-event-log/src/maxitor_event_log/actions/organization_event_action.py) commits one result and its receipt together. The [version opening](../../../packages/maxitor-plugin-event-log/src/maxitor_event_log/storage/event_log_storage.py) supplies the saved time. A delayed rename keeps the original writing time for display and appears only from its saved time. The journal is read-only. Restoring the original item requires a separate action in its owning plugin.

| Request under `/p/event_log/api/{organization}` | Result |
| --- | --- |
| `GET /entries?limit=50` | The list in descending queue order, an optional continuation and any missing sources. Pass `at` for a fixed UTC moment. Reuse a cursor only in that organization, grant and moment. |
| `GET /history/event_log_bars` | Counts of additions over `(from_at, to_at]`. Width ranges from one second to 30 days. A rename adds an entry. |

Each read requires a current administrator and a fresh grant check. The [page setup](../../../packages/maxitor-plugin-event-log/web/app/%5Borg%5D/history.ts) passes `{ bars: "event_log_bars" }` to `PanelPage.history`. Now shows activity bars without milestones. All entries in the selected interval count, including those on older pages. For example, four events saved in one minute add four to that minute's bar.

The page reads the selected time with `useMoment()`, sends it to `GET /entries?at=…` and follows `useWatermark` at Now. Opening a row uses the details already returned with it. There is no separate write to Now.

### What an acceptance guarantees

One PostgreSQL transaction commits a durable decision and every eligible copy. A queue belongs to a subscriber and organization. Position numbers increase across version changes. An ordinary subscriber and the journal each receive their own position and body. With zero recipients, the extension keeps the decision without a payload. Replaying the id returns that decision even if the set of subscribers changed.

The extension [schema guide](../../../packages/maxitor-extension-events/schema/events/README.md) explains partitions, receipts and recovery. The transaction for a plugin's business change is separate. A consumer has no responsibility for building the writer's queue.

## Receive one event safely

1. Declare a [subscription and receiver](../../../packages/maxitor-plugin-sdk/README.md#receiving-organization-events) in the plugin wheel. Each subscriber has one queue per organization, shared by all its receivers. The worker delivers the first outstanding position to the currently active version.
2. Bind [ReceiverAuthCoordinator](../../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/events/receiver_auth_coordinator.py) to the exact route. Resolve the organization code to its trusted UUID. Verify the core signature, subject `core:events`, sole role `events`, recipient, release, generation, organization and path before reading a receipt. The dedicated token lasts at most 60 seconds. The journal must also check the current approval on every request.
3. Decorate the AOA action class with [`@event_receiver`](../../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/events/receiver_access.py). Use the declared typed input and take the organization UUID from the verified context. Return HTTP 200 with the original id and `received: true` only after the result is durable.

For a subscriber with a Maxitor database, the installer calls [with_receipts](../../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/plugin_schema.py) automatically when it sees `events.receives` or `events.journal`. Leave the two SDK tables out of the plugin's `schema.yaml`. Derive the plugin resource from [HandledEventsStorage](../../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/events/handled_events_storage.py). In the action, pass the opened resource, verified organization UUID, typed delivery and an asynchronous operation to [`receive`](../../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/events/handled_events.py). For example, [Notes](../../../packages/maxitor-plugin-template/src/maxitor_notes/actions/invitation_accepted_action.py) handles a named `InvitationAcceptedEvent` by incrementing a private counter in the verified organization.

```python
from maxitor_plugin_sdk.events.handled_events import receive

return await receive(storage, organization, params, lambda: storage.count_invitation(organization))
```

The resource method must use that same connection and leave the commit to the SDK. The SDK locks the organization's saved position, checks for a duplicate and commits the receipt with the change. An exception rolls both back. A repeat returns success without incrementing again. Older receipts can be retired because the saved position only moves forward. External actions such as sending mail require their own protection against repeats.

A plugin without a Maxitor database gets a service key and no version schema, login or database address. It must make a repeat safe in its own durable store. The [two-subscriber test](../../../packages/maxitor/maxitor-core/tests/test_event_delivery.py) demonstrates a PostgreSQL resource and a separate SQLite store.

### When a reply is lost

In a local exercise the reader committed position 1, then lost its HTTP reply. The worker retried `POST /p/reader/api/atlas/events/input` with the same id. The second call returned HTTP 200 with the following body.

```json
{"id":"01a27eac-52f0-7fda-a214-4cc6ff2db694","received":true}
```

The reader had one result. The queue advanced to position 2. A timeout, an unavailable plugin or a malformed response leaves the current position pending. The call deadline is 30 seconds. Delays start at one second and double up to one hour. Retries continue indefinitely while eligible. Other subscribers and organizations can progress independently.

The private skip operation targets one failed position and id. It records the actor and an immutable decision, advances the queue and adds one summary to an eligible journal. Retrying the same decision returns its original id. A request already sent may still finish, so skipping cannot undo its effect. A late reply cannot advance the next position. The [administrator control](#resolve-one-failed-delivery) requires a fresh, writable tab.

### Changing the installation

Disabling a plugin or withdrawing journal access closes the affected period. On restart the worker checks eligibility again before sending. Re-enabling starts a new period. Previous results remain, and old outstanding positions do not cross that boundary.

The [controlled upgrade exercise](../../../packages/maxitor/maxitor-core/tests/test_event_handover.py) uses two prepared releases. The installer pauses writes for one organization and waits for the core to confirm outstanding submissions. It checks all unresolved inputs against the target and verifies copied rows, histories and receipts before activation. A timeout, incompatible input or verification failure leaves the old version active. A confirmed writer can switch while a subscriber is offline. This exercise covers compatible fixture schemas. It does not supply a general schema migration service.

## Approve the extension

Review the [wheel and its digest](../../../packages/maxitor-extension-events/README.md) with the same core build that will run it. In the [complete installation profile](../../how-to/run-the-core-locally.md#pin-the-build-and-grant-one-right), place these settings and rights under the verified entry for `events` version `1.4.0`. The numbers below match the [tested installation](../../../packages/maxitor-extension-events/README.md#measured-capacity-of-the-isolated-stand).

```yaml
sockets:
  events-accept: [accept, inspect, skip, report]
  core-reads: [version-events, enabled-plugins]
  worker: [deliver]
settings:
  MAXITOR_EVENTS_MAX_BATCH: "100"
  MAXITOR_EVENTS_MAX_PER_SECOND: "100"
  MAXITOR_EVENTS_KEEP_DELIVERED_DAYS: "7"
  MAXITOR_EVENTS_QUEUE_ALERT_DEPTH: "10"
  MAXITOR_EVENTS_QUEUE_ALERT_SECONDS: "30"
  MAXITOR_EVENTS_ATTEMPT_ALERT_COUNT: "3"
  MAXITOR_EVENTS_PENDING_ALERT_BYTES: "1048576"
```

The host checks the full grant set. This release runs acceptance, inspection, private reads, worker delivery and the private skip operation. The private `report` operation accepts process health independently of event submission.

All seven settings are decimal strings. The batch limit is at most 100. Retention can be zero. Other limits must be positive, with the pending alert strictly below 8 MiB. The rate applies across processes sharing a writer. HTTP 429 means that the request did not receive a new decision. Retry with the original ids. A registry outage or missing current partition returns HTTP 503. Already confirmed ids remain safe to retry.

The web process stores a SHA-256 verifier for each configured installer, runner and worker key in [platform storage](../../../packages/maxitor/maxitor-core/schema/platform/README.md). The issuer and the acceptance route check revocation. Restarting with the same digest preserves a revocation. Rotate by updating the owning process's protected key file and the corresponding verifier in web configuration, then restart the services. See the [process settings](../../../specs/091-plugin-events/contracts/operations.md#operator-settings). The web signing key stays in web.

## Run delivery

Start the approved core web process first. Run the worker under a separate supervisor with the same `MAXITOR_EXTENSIONS_DIR` selection and access to its protected events profile. Supply the worker's own `MAXITOR_EVENTS_WORKER_KEY_FILE` and configure the corresponding `MAXITOR_EVENTS_WORKER_KEY_SHA256` verifier in web. Keep installer credentials, the web signing key and the core database login out of the worker environment. The database address must contain no credentials, query or fragment. The extension obtains its private login from the prepared deployment.

```sh
export MAXITOR_EVENTS_CORE_URL=http://127.0.0.1:8020
export MAXITOR_EVENTS_DATABASE_URL=postgresql://127.0.0.1:5432/maxitor
maxitor-core worker events
```

The [launcher](../../../packages/maxitor/maxitor-core/maxitor/core/extensions/event_worker.py) checks the selected wheel, migration ledger and web generation before delivery. It performs no setup. The supervisor must restart the worker after a selection change. The worker prepares tomorrow's UTC partition and removes only closed days whose last resolution has passed the configured retention period. One unresolved position protects the entire day. Permanent decisions and plugin results survive cleanup.

## Review incoming access

Open **Settings → Plugins** and choose **Details** or **Install**. Under **Incoming events**, read each source, receiver, event name, channel and level together. Expand **Current matches** to see the combinations the selected source actually offers. For example, a writer offering `Login/security/warning` and `Edit/business/info` has no match for `any/security/info`. A new `Login/security/info` offer would start matching automatically. Check the warning even when the current list is empty. The [graph projection](../../../packages/maxitor/core/graph_map/maxitor/graph_map/assemble.py) resolves selected offers on a display copy. A protected journal reference stays separate.

**Event Log** requests a distinct organization permission. Verify the organization, extension version, wheel version and SHA-256 digest. Review the list of enabled writers and coverage gaps. A writer without capture cannot contribute events. Approval covers the core, all enabled plugins, future writers and every level and channel, including debug and security. Only the organization's administrators can open the journal.

The checkbox starts clear. **Cancel** leaves the installation untouched. Select the checkbox and **Approve and install** in the same writable tab. A changed release or review requires reopening the plan. PostgreSQL checks the approval again when enabling the installation. The controlled upgrade also checks pending inputs before a switch.

Open the installed plugin's details and choose **Withdraw journal access**, then **Confirm withdrawal**. Once the transaction commits the old approval stops working, including for direct links and previously issued credentials. Open tabs, including followers, close their views and check access again. Reapproval starts a fresh period. A gap is never filled in later. The Event Log plugin and its history page are part of phase 7.

## Resolve one failed delivery

Open **Settings → Plugins → Installed** and view the receiving plugin's details. An enabled subscriber with pending deliveries shows its own queue, including the depth, oldest age, current event name, id, position, failed attempts, safe error and next retry. Status refreshes every 15 seconds while the details are open. Choose **Refresh status** to check immediately. The operator view reports service availability separately.

1. Check the blocked subscriber first. Repairing it lets the next successful attempt move the queue forward automatically.
2. If the organization chooses to give up on this event, review the organization, subscriber, position and event id in a writable administrator tab. Choose **Skip further delivery attempts**.
3. Read the warning. “The queue will continue. An attempt already sent may still finish. Changes already made will remain.” **Cancel** sends no request. Confirming saves one compliance decision for the exact position. HTTP 409 means that position changed or was already resolved. Refresh before acting again.

## Diagnose a writer

Configure `MAXITOR_EVENTS_OPERATOR_ACCOUNTS` on the core web process as a comma-separated list of distinct account UUIDs. The empty default grants no access. An organization administrator needs a separate entry for installation diagnostics. Open **Event delivery** from the account menu or visit `/events` directly. The read-only page shows queues across organizations, unconfirmed bytes, oldest pending time, report time, failed writes, limit refusals and final refusals. The latest 50 final refusals show only the writer, id, time and reason. For example, `unknown_organization` identifies a rejected submission that never entered a subscriber queue.

The [SDK sender](../../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/events/sender.py) reports independently of normal submissions, about every 15 seconds and on failures. The server timestamps each report. After 45 seconds without a new report the operator sees **Report overdue**. Treat missing reports as unknown. The worker logs the same alarm categories and records recovery. Logs and status responses omit event bodies, private addresses and credentials.

| Signal | First check |
| --- | --- |
| Failed write or rising unconfirmed bytes | Inspect the writer's connection to the core and PostgreSQL availability. Keep the process alive for retry. |
| Limit refusal | Check batch size, sender capacity and the aggregate rate across processes using the same writer. |
| Final refusal | Match the event id to the writer's log and fix the recorded reason. Other valid events continue. |
| Pending queue with failed attempts | Check the receiver's availability and response. Other subscribers can still progress. |
| Overdue report | Check the process, its credential and the health route before trusting its last counters. |

The configured depth, age, attempt and byte thresholds are inclusive. Write failures, final refusals and limit refusals raise alarms immediately. Recovery needs fresh evidence. A successful health request alone cannot remove an outstanding delivery.

## Verify locally

Follow the [package review](../../../packages/maxitor-extension-events/README.md#review-the-wheel), [writer exercise](../../../specs/091-plugin-events/quickstart.md#phase-3-writer-recovery) and [delivery exercise](../../../specs/091-plugin-events/quickstart.md#phase-5-delivery-and-recovery). The [operations exercise](../../../specs/091-plugin-events/quickstart.md#phase-6-access-and-diagnostics) covers scope and recovery. The PostgreSQL tests use an isolated temporary database and run the package's own migration. They require Docker and do not use an existing organization.
