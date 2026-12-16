# Using the events extension in Maxitor

**Guide draft for #95** · The commands and new interfaces on this page target the planned release. Verify them against the packaged examples before publishing the guide. The [test installation](quickstart.md) supplies the wheels, release inventory and generated profile.

## What you will see

Open Event Log in one organization. Its Now scale brings together events from the core and every enabled plugin. Choose a time to inspect the journal as it stood then. If someone accepts an invitation, adds Payments in Notes, renames it to Billing and later closes a task in another already enabled plugin, you can trace the four events without opening the writers' databases.

The platform administrator installs `maxitor-extension-events` once. The organization administrator chooses `maxitor-plugin-template` (Notes) and `maxitor-plugin-event-log` independently. Each example requires the extension. Neither plugin depends on the other. Maxitor can operate without the extension for plugins that need no delivery.

```mermaid
flowchart LR
    C["Core · invitation accepted"] --> E["events · validate identity and organization"]
    N["Notes · item added or renamed"] --> E
    T["Example plugin · task closed"] --> E
    E -->|Ordinary subscription to invitation acceptance| A["Notes · count once"]
    E -->|Approved journal entries| L["Event Log · save each fact once"]
    L --> P["Administrator · Now, activity bars and row details"]
```

Accepting an invitation increases the Notes counter and adds one metadata entry to the authorized journal. Adding and renaming an item add two separate entries with their original titles. Closing the task adds another entry even if the plugin has no public subscriptions or offers.

## For the platform administrator

### 1. Select and review the extension

Use a matching release of Maxitor, the SDK and the installer. The new tools require `passport: 2` in `maxitor-core.yaml`, even on an installation without delivery. If a check reports format 1, select the new core wheel in the upgrade profile. After the upgrade, check `GET /api/v1/core/passport` for format 2 and `events.sends`. Maxitor 4.23.0 uses SDK 2.1.0 and accepts existing SDK 1.x plugins using formats 3 and 4. They can continue operating without a rebuild. To declare events, use SDK 2.x and plugin passport format 5. Check [plugin compatibility](contracts/declarations.md#plugin-sdk-compatibility) before upgrading.

Use the [extension installation workflow](../../docs/extensions/tutorial/index.md) and the release bundle for the exact target core. Review the extension's source, dependencies, fingerprint and requested operations. An extension runs trusted code inside the core. A plugin developer cannot install it by adding a dependency.

The following is the `events` entry inside the complete setup profile. Keep every previously installed identity in the profile. The example hash illustrates the required shape. Use the digest that the release builder computed for your wheel.

```yaml
extensions:
  - id: events
    package: maxitor-extension-events
    version: "1.0.0"
    wheel: wheels/maxitor_extension_events-1.0.0-py3-none-any.whl
    sha256: "0000000000000000000000000000000000000000000000000000000000000000"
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

The three sockets let the core accept and inspect work, answer narrowly scoped registry questions and supervise background delivery. Review the [rights and refusal cases](contracts/authority.md) and [settings table](contracts/operations.md#operator-settings). Try the review profile with `enabled-plugins` missing. Setup must identify the denied request and leave the selected deployment unchanged. Restore the approved profile before continuing.

### 2. Prepare writers and start delivery

Select the independent `maxitor-extension-events` wheel. For phase 3 grant only `events-accept: [accept]` and use `settings: []` in the passport. The full profile above describes the later delivery and monitoring phases. The installer prepares the private `ext_events` schema in the existing PostgreSQL database. Keep core process credentials in protected configuration files. Web holds signing authority. The runner already supplies the plugin's own service key and gateway address. Plugin authors need no event tables, database access, persistent mounts or sender process.

Run `maxitor extension check` against the selected core, then `maxitor setup --profile` with the complete profile. Restart the core on the selected generation. After activation, start `maxitor-core worker events` under the service supervisor. The [stand commands](quickstart.md#prepare-the-isolated-installation) exercise these steps under separate accounts. Check Plugins for worker availability, current writer reports, an empty queue and no unresolved permission alarms.

### 3. Review access for one organization

1. For the [four-event example](quickstart.md#inspect-the-organization-journal), enable Notes and the example plugin and prepare the invitation. The ordinary Notes subscription selects the core's invitation acceptance on the business channel at info level. Verify the preview. A wildcard may gain matches on the named source when that source changes. It can never grant organization-wide access.
2. In Plugins, select Event Log for the intended organization. Check the package, version and digest. The journal covers core events, every enabled plugin, future writers and every channel and level. This includes security and debug events. Review the separate journal permission before approving it. Cancel to leave access unchanged.
3. Check coverage in Plugins. If a writer cannot report typed facts, upgrade that writer and verify that reporting resumes. The panel flags the gap. No historic facts are imported from old logs.
4. To stop access, withdraw the grant in Plugins. The server stops serving the journal as soon as the change is saved. When Maxitor notifies the organization's tabs, the open journal and its history close, including in Follow. Check a saved link and previously opened row details. Both must deny access. Saved entries stay in the journal. A subsequent approval starts a new period. Events written during the gap stay outside the journal. Replacing the approved release requires a fresh review.

The [journal contract](contracts/organization-journal.md) specifies the installation checks. An operator who can diagnose delivery still needs the organization's administrator rights to read its journal.

## For the plugin author

### Publish one fact

1. Define a typed event in your domain. The [Notes events](../../packages/maxitor-plugin-template/src/maxitor_notes/events.py) show the actual fields. Creation carries `item_id` and `title`. Rename carries `item_id`, `old_title` and `new_title`. Keep note bodies, secrets and unrelated action data out of these public types.
2. Include the event in the domain's closed event list, declare it on the emitting aspect with `@emits` and write the fact through the normal logging call. See [AddItemAction](../../packages/maxitor-plugin-template/src/maxitor_notes/actions/add_item_action.py) and [RenameItemAction](../../packages/maxitor-plugin-template/src/maxitor_notes/actions/rename_item_action.py). Both record after the store operation succeeds. Saving the same title emits nothing.
3. Declare the extension version and explicit `events.sends` combinations in the [Notes passport example](contracts/declarations.md#passport-examples). Use the SDK's passport-driven machine. It supplies recording and transport. A writer neither selects its recipients nor makes an HTTP call for each change.
4. Keep the event's name, fields, channels and levels compatible. Adding an optional field can preserve the release line. Removing a field or one of the promised channels requires a major release. Check the built wheel and its graph evidence before distributing it.

### Include a fact in the organization journal

Use the SDK machine and a declared typed organization event even if no other plugin needs to act on it. Include it in graph export and check that the release reports capture support. For an ordinary request use the organization bound to the action. Do not choose a destination, duplicate the log call or transmit unrelated action input. Outside public offers SDK 2.1 still sends the declared plugin fields for the approved journal. Use a fieldless type when metadata is sufficient. No `sends` declaration is required for this protected route. Text log lines and sign-ins without an organization stay outside it.

For example, when Notes renames an item in Atlas, `events` asks the core which enabled plugins in Atlas subscribe to Notes. The core finds those plugins through `enabled-plugins` and reports journal approval separately. The extension reads their declarations through `version-events` and matches the event name, channel, level and time. Notes never needs a list of recipients.

The `events` extension prepares a separate `JournalEvent` for the authorized installation even when no ordinary subscription matches. The original id, source, event name, time, channel and level identify the fact. All supplied plugin fields appear in row details. A [note edit](../../docs/extensions/events/index.md#identify-an-edit-in-notes) carries five fields without draft text. Core events show metadata only. A new event type works without installing a new journal release. To let a different plugin act on typed fields, publish the combination through `sends` and have the recipient declare `receives`.

### Receive a core event

Notes already depends on the core. It declares `from: core` and selects `InvitationAcceptedEvent` with `business` and `info`. When someone accepts an invitation, the core obtains the organization from that invitation. An ordinary sign-in has no organization and cannot trigger this counter.

Give the invitation receiver the SDK's delivery role and organization check. In one transaction, claim the event identity and increment that organization's internal count. Reply only after saving. When the same event returns, acknowledge the existing result. The test sends one acceptance twice and another once. It must observe counts 1, 1 and 2. A separate organization remains at zero. This example adds no user-facing counter or invitee records.

### Receive another plugin's events

Declare Notes as a **direct** plugin dependency and `events` as an extension dependency. Copy the [Notes observer fixture declarations](contracts/declarations.md#passport-examples) and replace identities, source, compatible releases and receiver paths for your own plugin. Never import the other plugin. Use its published wire contract to define the receiving types.

| Input | Author decision |
| --- | --- |
| `from` | Use `core` or the declared global plugin id. A dependency's dependency is outside your access. |
| `events`, `channels`, `levels` | Name all three. A list narrows access. `any` accepts present and future matches in its dimension. All three must match one offered combination. |
| `receiver` | Name a real action path of your plugin. Named facts use `ReceivedEvent[E]`. A wildcard event name uses `ReceivedAnyEvent`. A shared handler must accept each selected input. |
| Duplicate subscriptions | Matching declarations for one receiver share a queue position. If one match uses `events: any`, the receiver gets the complete public fields through `ReceivedAnyEvent` in either order. A wildcard channel or level alone keeps the named input typed. Two different receivers for the same fact cause review to fail. |

Follow the [wire example and acknowledgement rules](contracts/delivery.md#receiver-and-retries). For a creation, save the supplied title. For a rename, save both supplied titles. Store the result together with the SDK receipt. A database-free subscriber needs its own durable duplicate check. Do not delete a receipt merely because it is old. A stalled delivery may return weeks later.

Expose your saved results through the plugin's ordinary read action. Check the reader's organization and administrator access on that action. The receiver accepts only the worker's token. A browser cannot use that token to browse the log. Use the event time for display and the save time for historical visibility. The [worked example](quickstart.md#inspect-the-organization-journal) covers both times.

## What you can see and undo

For this example, enable Notes and the example plugin and prepare the invitation before approving a fresh journal. Open **Event Log → Now** in the authorized organization. Each saved event adds one to the bar for its interval, including a rename. The journal has no milestones. Open a row to see its details. The writer time tells you when the fact occurred. The saved time tells you when it became visible in this journal.

| Saved at | What the administrator sees in the entry | Entries visible at that time |
| --- | --- | --- |
| 14:03:15 | Core · Invitation accepted, without personal details | 1 |
| 14:03:21 | Notes · Item added · Payments | 2 |
| 14:03:26 | Notes · Item renamed · Payments → Billing, written at 14:03:23 | 3 |
| 14:03:30 | Example plugin · Task closed | 4 |

Select 14:03:21 on Now. The journal now ends with Payments and has two entries. Copy its address and reload. The two entries stay visible. At 14:03:24 the rename was still in transit, so that view also contains two entries. Return to **Now** to see all four. Retrying delivery never adds a fifth entry. Looking back cannot edit Notes, move a queue or increase the invitation counter.

Try adding a plugin in a separate organization with Event Log already running. The core records the installation or reactivation. When you close a task, the plugin contributes its own event. Open both entries in the journal. The original approval covers the new plugin and the journal keeps every other event from the installation too.

To implement this behavior in another plugin, store its result and receipt in the same transaction. Use versioned storage for the visible result. Event Log declares `indexes: [[queue_position]]` in `schema.yaml`. Maxitor prefixes the organization key and automatically indexes each new history table by organization and version start. Leave `valid_from_at` to the installer. When the page opens, give `PanelPage` its `history` property and read the selected moment with `useMoment()`. Register the [activity bars action](contracts/organization-journal.md#one-native-history) as the only history GET. Pass `{ bars: "event_log_bars" }` to the panel. Use the version opening to count each saved event and apply the same access decision to both list and bar reads. The core renders the [standard scale](../../docs/plugins/history.md). Operational receipts and the private counter stay outside the page.

A reversal needs an authorized operation in the source plugin. For example, [rolling back a Notes publication](../../packages/maxitor-plugin-template/src/maxitor_notes/actions/rollback_publication_action.py) creates a new revision. An independently recorded organization event for that operation gets a new entry. Neither earlier entries nor their titles change.

## Check the delivery path

In **Settings → Plugins**, open [Event delivery](../../docs/extensions/events/index.md#resolve-one-failed-delivery) to compare the affected queue with other subscribers. For writer reports, open the account menu's [Event delivery](../../docs/extensions/events/index.md#diagnose-a-writer) entry at `/events` with an account listed in `MAXITOR_EVENTS_OPERATOR_ACCOUNTS`. The operator can see the latest 50 refusal ids and reasons across the installation. A stale report indicates 45 seconds without fresh data. A green queue alone cannot confirm that a writer is reporting.

## When a row is missing

| Observation | Check and recovery |
| --- | --- |
| The installer refuses the plugin | Compare extension version, direct dependencies, declared filters, receiver role and accepted types with the version inventory. Resolve the reported mismatch and retry. |
| No matching rows | Check the grant, writer coverage and enabled periods. For a Notes rename verify the title actually changed. Earlier events are never imported. Check Now versus the selected past moment. |
| The writer reports a backlog | Check the core, network, limits and PostgreSQL. Keep the sender alive until outstanding ids are confirmed. Committed facts survive replacement. |
| A writer upgrade is deferred | The old version resumes serving the organization. Restore intake, check the original sender's confirmations and retry the upgrade. Leave its storage attached to that release. The installer waits up to `MAXITOR_EVENTS_DRAIN_TIMEOUT_SECONDS` for the core's answer. Subscribers can finish later. |
| One event is rejected at intake | Read the identity and reason in platform diagnostics. Correct the writer. Valid neighboring records proceed. A temporary limit refusal remains pending. |
| One subscriber is stuck | Inspect the oldest pending position, retry count and sanitized reason in Plugins. Restore the subscriber or deploy a compatible fix. Other subscribers and organizations can continue. |
| A version cannot activate | Check pending types against the replacement receiver. Process them on the old version or explicitly skip individual blocked heads. Recheck before switching. |
| The administrator decides to skip | Check the organization, plugin, position and event id. “Skip further delivery attempts” lets the queue continue even when the plugin is offline. A request already sent may still finish. The action cannot undo a completed effect. Check the compliance record and next head. |

Delivery starts at the PostgreSQL intake commit. A process that dies after saving the business change and before this commit can lose the event. The logger waits up to one second. If the result is still unknown the live SDK retries from bounded memory. A declared reversal creates a separate fact. See [failure exercises](quickstart.md#failure-exercises) and [retention](data-model.md#ordering-and-cleanup). A plugin's business records have a separate lifetime from the delivery queue.
