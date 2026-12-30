# Publish and receive organization events

[Organization events](index.md) · [Setup](setup.md) · [Example receiver](../../plugins/tutorial/17-depending-on-another-plugin.md)

Choose an ordinary subscription to act on particular changes. Choose the [approved journal](journal.md) for a read-only record of all enabled writers. A direct call is useful when the caller needs an answer now. The [path diagram](index.md) shows where the two delivery confirmations occur.

## Declare one release

In the [Notes passport](../../../packages/maxitor-plugin-template/src/maxitor_notes/maxitor-plugin.yaml), `passport: 7` and `sdk: 2` describe the plugin format and runtime major. The package requires `maxitor-plugin-sdk>=2.5,<3`. The excerpt shows the event-related fields. The [protected note target](../../plugins/protected-references.md) has a separate declaration. Its availability is independent of the delivery worker. Review a change before installing another version.

```yaml
requires:
  maxitor: ">=4.28,<5"
  node: ">=22"

dependencies:
  - extension: events
    version: ">=1.4,<2"
events:
  sends:
    - event: ItemAddedEvent
      channels: [business]
      levels: [info]
    - event: ItemRenamedEvent
      channels: [business]
      levels: [info]
  receives:
    - from: core
      events: [InvitationAcceptedEvent]
      channels: [business]
      levels: [info]
      receiver: /events/invitation-accepted
```

The [core declaration](../../../packages/maxitor/maxitor-core/maxitor/core/maxitor-core.yaml) uses the verified organization field for an acceptance outside an organization URL.

```yaml
events:
  sends:
    - event: InvitationAcceptedEvent
      channels: [business]
      levels: [info]
      organization_field: organization_id
```

Rebuild `graph.json` and the wheel after changing a type, emitting aspect, or receiver. The SDK exports `event-contract.json` from the graph. [Check the packages](setup.md#run-an-isolated-example) against the actual core and writer catalog. A type in the catalog can reach the journal. An ordinary receiver needs an offered combination too.

## Send an event from a plugin

Start with the [Notes backend](../../../packages/maxitor-plugin-template/src/maxitor_notes/app.py). It verifies the live adapter against the event contract in its wheel. The process uses one [EventMachine](../../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/events/machine.py) for the lifetime of the application. The runner supplies the gateway URL, version service key and writer deployment identity to a backend with verified capture support. A plugin author supplies no queue, credentials for the extension or separate worker.

1. Define a typed [event](../../../packages/maxitor-plugin-template/src/maxitor_notes/events.py) in your domain. Declare the event, channel and level on the emitting action with `@emits`. Rebuild the graph and package the plugin with its contract.
2. Resolve the organization id through the verified request and membership check. A URL code alone cannot supply that id. For a core action outside an organization address the reviewed event must carry its organization explicitly.
3. Emit the event once at the point where the business change has succeeded. [AddItemAction](../../../packages/maxitor-plugin-template/src/maxitor_notes/actions/add_item_action.py) logs after the item transaction commits. Inside that action the essential call is

```python
from maxitor_plugin_sdk.events.event_record import organization_scope

with organization_scope(organization_id):
    await box.info(Channel.business, "Item {%var.item_id} added: {%var.title}", ItemAddedEvent(item_id=item_id, title=params.title))
```

[RenameItemAction](../../../packages/maxitor-plugin-template/src/maxitor_notes/actions/rename_item_action.py) emits only when the title changes. Renaming Payments to Billing twice produces one rename. Changing Billing back to Payments creates a new fact with a new id. An event does not undo the item transaction.

## What leaves the plugin

The logger selects the concrete event, channel and level against the reviewed wheel. It assigns one UUIDv7 and one UTC writing time. It ignores unscoped events and keeps ordinary logging active even when the extension is absent.

For a journal-only event, declare the type in the domain and the action's `@emits`, then call `box.info` after the change with the same verified organization binding. Leave the type out of `events.sends`. SDK 2.1 includes the type in the catalog and sends the fields defined by the plugin, even without a public offer. Ordinary subscribers cannot select it. The [Notes actions](../../../packages/maxitor-plugin-template/README.md) use this path when someone adds, edits or deletes a note, discards a draft change, publishes a revision or restores a publication. Of those six events, `NoteEditedEvent` supplies the editor and note identifiers. The other five have no fields. A repeat that leaves the draft unchanged creates no entry.

The [Notes 0.23.1 passport](../../../packages/maxitor-plugin-template/src/maxitor_notes/maxitor-plugin.yaml) offers creation and rename events on `business/info`. The following example shows the SDK request to `POST /api/v1/events/accept` after a member creates an item.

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

The [routing action](../../../packages/maxitor-extension-events/src/maxitor_events/actions/route_event_action.py) matches the event name, channel and level as one combination. A plugin can subscribe to the core and to its declared direct dependencies. Two matching rules for the same receiver produce one copy. The event-name wildcard `events: any` preserves all validated public fields. A wildcard on just the channel or level keeps the named input. A named input drops optional additions outside its reviewed schema. See [receiver compatibility](#add-a-field-without-breaking-a-named-receiver) for a concrete overlap.

## Choose which events must work together

An observer can count item additions even when it cannot process renames. Give each event its own rule.
Use the [standalone observer passport](../../../packages/maxitor/maxitor-core/tests/events_host/fixtures/optional_observer/src/optional_observer/maxitor-plugin.yaml)
as a starting point. Keep `optional: true` on the dependency and use the full plugin id in each `from`.

```yaml
passport: 6
sdk: 2
requires:
  maxitor: ">=4.28,<5"
  node: ">=22"
dependencies:
  - extension: events
    version: ">=1.5,<2"
  - id: io.github.bystrovmaxim.notes
    name: notes
    version: ">=0.23,<1"
    optional: true
events:
  receives:
    - from: io.github.bystrovmaxim.notes
      events: [ItemAddedEvent]
      channels: [business]
      levels: [info]
      receiver: /events/item-added
    - from: io.github.bystrovmaxim.notes
      events: [ItemRenamedEvent]
      channels: [business]
      levels: [info]
      receiver: /events/item-renamed
```

If the observer needs both events to maintain a useful index, replace the **entire** `receives` list
with this single rule. Its [receiver](../../../packages/maxitor/maxitor-core/tests/events_host/fixtures/optional_observer/src/optional_observer/app.py)
accepts `ReceivedEvent[Added] | ReceivedEvent[Renamed]`. Each delivery still carries one event.

```yaml
- from: io.github.bystrovmaxim.notes
  events: [ItemAddedEvent, ItemRenamedEvent]
  channels: [business]
  levels: [info]
  receiver: /events/items
```

Maxitor compares each rule with one writer release at a time. The same release must offer every named
event on all requested channel and level combinations, with fields the receiver can read. For an
otherwise approved connection, the difference is visible in the number of active rules.

| Public offers in the selected release | Separate rules | One list |
| --- | --- | --- |
| Only addition on `business/info` | 1, additions arrive | 0, the missing rename holds both back |
| Addition and rename on `business/info` | 2, additions continue and renames begin | 1, both begin together |

The [optional exercise](setup.md#verify-optional-delivery) uses two releases of a private writer to make
this change. Notes already offers both. Compare `rules.separate.active_rules` and `rules.grouped.active_rules`
in `optional.json` for the counts `[1, 2]` and `[0, 1]`.

### Check access before expecting an event

Run [both release checks](setup.md#check-an-optional-subscriber). An unknown writer leaves the optional
checks pending. An invalid receiver route or two overlapping rules that target different actions
reject the release even with an empty catalog. An incompatible optional rule stays inactive while
the rest of the plugin can operate. A missing required writer blocks the release.

In **Settings → Plugins**, open **Details** and check **Incoming events** for this organization.

| What you see | What to check |
| --- | --- |
| Waiting for verification. The source has no listed release. | Supply a reviewed writer release. |
| The source version is outside the accepted range. | Compare the selected release with the dependency range. |
| Administrator approval is required. | Review the requested connection with an organization administrator. |
| The source does not offer ItemRenamedEvent. All events are required by this rule. | Check the public offers or split the rule if additions are useful alone. |
| Active | Read **Matches** and **Since**. Check the original writing time against each match. |

An optional dependency alone gives no event access. The selected writer must match both the declared id
and name. Both plugins must be enabled in this organization and authorization must still be current.
For an existing optional connection, publish a new format 6 subscriber with explicit rules and the floors
above. Use SDK 2.5.0 to rebuild and check its contract. Earlier tools rejected optional event sources.
A required connection can remain required. To change it, [review queued deliveries](operations.md#changing-the-installation)
before switching versions. The [tutorial](../../plugins/tutorial/17-depending-on-another-plugin.md#subscribe-to-an-optional-provider)
walks through a complete release.

## Follow an interruption in coverage

Leave Notes enabled in Atlas. Connect the observer at 10:00 UTC. Once its first delivery finishes,
switch to a release without the Notes rules at 10:10. Restore them at 10:20. Compare four distinct
event ids in the [isolated example](setup.md#verify-optional-delivery).

| Original writing time | New copies for the observer | Reason |
| --- | --- | --- |
| Just before 10:00 | 0 | Access has yet to start. |
| 10:00 | 1 | The start instant counts. |
| 10:15, first submitted after 10:20 | 0 | The write falls in the gap. |
| 10:20 | 1 | A new period starts. |

In `optional.json`, `timeline.optional_copies` is `[0, 1, 0, 1]` and `effects` is 2. After a restart,
repeating all four ids leaves `replay_copies` at zero. Even a decision with no recipients survives.
The [journal](journal.md#compare-a-receiver-with-the-journal) can record events during that gap under
its own approval.

A compatible upgrade preserves the start of each uninterrupted match. Adding `events: any` starts new
coverage for the full input. A delayed write covered only by an earlier named rule keeps its named
fields. The wildcard reaches public offers from that writer, including future ones within the chosen
channels and levels. Review debug and security traffic before widening those filters.

### Add a field without breaking a named receiver

An observer declares a direct dependency on `io.github.bystrovmaxim.notes`. For the basic case, copy the [two named subscriptions](../../../packages/maxitor/maxitor-core/tests/events_host/fixtures/notes_observer/maxitor-plugin.yaml). For a receiver that explicitly supports both input shapes, the following alternatives can overlap.

```yaml
events:
  receives:
    - from: io.github.bystrovmaxim.notes
      events: [ItemRenamedEvent]
      channels: [business]
      levels: [info]
      receiver: /events/item-renamed
    - from: io.github.bystrovmaxim.notes
      events: any
      channels: [business]
      levels: [info]
      receiver: /events/item-renamed
```

If a new release adds optional `revision: 8` to a rename, a named `ReceivedEvent[Renamed]` continues to see `item_id`, `old_title` and `new_title`. With both matches the [shared receiver](../../../packages/maxitor/maxitor-core/tests/events_host/fixtures/notes_observer/app.py) gets one `ReceivedAnyEvent` including `revision` in either order. Different receiver paths for the same potential match fail admission. Handle unknown event names explicitly before taking action. Broad filters increase traffic and accept future matches. Narrow the declaration when you only need one event.

A writer that removes a promised field or combination must plan a breaking release and account for installed subscribers and pending deliveries. A business reversal emits a separate fact when the writer performs it. One subscriber can receive both events, another only the original. Returning success from the reversal never deletes the original receipt.

### What an acceptance guarantees

One PostgreSQL transaction commits a durable decision and every eligible copy. A queue belongs to a subscriber and organization. Position numbers increase across version changes. An ordinary subscriber and the journal each receive their own position and body. With zero recipients, the extension keeps the decision without a payload. Replaying the id returns that decision even if the set of subscribers changed.

The extension [schema guide](../../../packages/maxitor-extension-events/schema/events/README.md) explains partitions, receipts and recovery. The transaction for a plugin's business change is separate. A consumer has no responsibility for building the writer's queue.

## Receive one event safely

1. Declare a [subscription and receiver](../../../packages/maxitor-plugin-sdk/README.md#receiving-organization-events) in the plugin wheel. Each subscriber has one queue per organization, shared by all its receivers. The worker delivers the first outstanding position to the currently active version.
2. Bind [ReceiverAuthCoordinator](../../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/events/receiver_auth_coordinator.py) to the exact route. Resolve the organization code to its trusted UUID. Verify the core signature, subject `core:events`, sole role `events`, recipient, release, generation, organization and path before reading a receipt. The dedicated token lasts at most 60 seconds. The journal must also check the current approval on every request.
3. Decorate the AOA action class with [`@event_receiver`](../../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/events/receiver_access.py). Use the declared typed input and take the organization UUID from the verified context. Return HTTP 200 with the original id and `received: true` only after the result is durable.

For a subscriber with a Maxitor database, the installer calls [with_receipts](../../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/plugin_schema.py) automatically when it sees `events.receives` or `events.journal`. Leave the two SDK tables out of the plugin's `schema.yaml`. Derive the plugin resource from [HandledEventsStorage](../../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/events/handled_events_storage.py). In a guarded write transaction, pass the resource, verified organization UUID and typed delivery to [`ClaimEventAction`](../../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/events/handled_events.py). For example, [Notes](../../../packages/maxitor-plugin-template/src/maxitor_notes/actions/invitation_accepted_action.py) handles a named `InvitationAcceptedEvent` by incrementing a private counter in the verified organization.

```python
async with storage.write_transaction():
    claim = await box.run(ClaimEventAction, ClaimEventParams(
        organization_id=organization, event=params,
    ), {RECEIPTS: storage})
    if claim.apply:
        await storage.count_invitation(organization)
return ReceivedResult(id=params.id, received=True)
```

The [write guard](../../plugins/versioned-storage.md) verifies that this installation still has access. The SDK locks the organization's saved position and checks for a duplicate. Use the same connection for the change so the transaction commits both the receipt and the result. An exception rolls both back. A repeat returns success without incrementing again. Older receipts can be retired because the saved position only moves forward. External actions such as sending mail require their own protection against repeats.

A plugin without a Maxitor database gets a service key and no version schema, login or database address. It must make a repeat safe in its own durable store. The [two-subscriber test](../../../packages/maxitor/maxitor-core/tests/test_event_delivery.py) demonstrates a PostgreSQL resource and a separate SQLite store.

### When a reply is lost

In a local exercise the reader committed position 1, then lost its HTTP reply. The worker retried `POST /p/reader/api/atlas/events/input` with the same id. The second call returned HTTP 200 with the following body.

```json
{"id":"01a27eac-52f0-7fda-a214-4cc6ff2db694","received":true}
```

The reader had one result. The queue advanced to position 2. A timeout, an unavailable plugin or a malformed response leaves the current position pending. The call deadline is 30 seconds. Delays start at one second and double up to one hour. Retries continue indefinitely while eligible. Other subscribers and organizations can progress independently.

### Keep retries harmless

The [receipt helper](../../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/events/handled_events.py) locks the organization's saved mark. It checks the event id and queue position, claims the receipt and runs the effect on the same connection before committing. A higher acknowledged mark lets the plugin retire older receipts. An old in-flight attempt below that mark still receives an acknowledgement without repeating the effect. An exception rolls back the receipt and effect together. External side effects need their own idempotency key.

A storage-free publisher only needs the SDK. For a storage-free receiver use an operation that is safe to repeat, such as assigning the same state by source id, or a durable idempotency service. A local variable disappears when the process exits. See the [test receiver](../../../packages/maxitor/maxitor-core/tests/events_host/fixtures/stateless) and [recovery after a lost reply](operations.md#when-a-reply-is-lost).

For a complete exercise, [test repeated and foreign requests](../../plugins/tutorial/13-tests.md#event-receivers) and [read the saved fields](journal.md).
