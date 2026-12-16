# Recording organization events

Maxitor 4.23.0 can accept typed organization events from the core and plugins using SDK 2. The administrator installs the separate [events extension](../../../packages/maxitor-extension-events/README.md) once. A plugin can send events even if it has no database.

In phase 4 of [#95](https://github.com/bystrovmaxim/gnomon/issues/95), a receipt confirms that PostgreSQL recorded the decision and all matching queue entries. Delivery to a running plugin and the Event Log page follow in later phases. The existing Now controls stay unchanged.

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

Notes 0.19.0 has typed events for creation and rename. It has no public offers yet. The SDK therefore sends metadata alone. Here is an illustrative request body for `POST /api/v1/events/accept` after authentication.

```json
{
  "records": [{
    "id": "019b76da-a800-7001-8000-000000000025",
    "organization_id": "8119384a-b112-4c29-a563-d728537cb19d",
    "written_at": "2026-01-01T00:00:00.000000Z",
    "event": "ItemAddedEvent",
    "channel": "business",
    "level": "info",
    "metadata_only": true
  }]
}
```

For a public offer, the `fields` object replaces `metadata_only`. The SDK and core both validate its shape, exclude sensitive values and mask email addresses. The rendered message, business action parameters and state never form part of the record. A writer cannot choose recipients.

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

An organization administrator must separately approve the exact Event Log release. The writer, journal installation and current approval must all cover the writing time. A new installation or a new grant cannot import earlier events. A grant can authorize metadata for a writer that has no public offers or ordinary subscribers.

The [journal action](../../../packages/maxitor-extension-events/src/maxitor_events/actions/project_journal_event_action.py) copies the source, event name, channel, level, writing time and delivery identifiers. Only reviewed Notes creation and rename offers on `business/info` can add an item id and titles. A rename can include the prior title. The journal excludes other fields, note text and transport diagnostics. Current Notes emits metadata until it declares those public offers. Each journal copy carries its grant generation in private storage.

### What an acceptance guarantees

One PostgreSQL transaction commits a durable decision and every eligible copy. A queue belongs to a subscriber and organization. Position numbers increase across version changes. An ordinary subscriber and the journal each receive their own position and body. With zero recipients, the extension keeps the decision without a payload. Replaying the id returns that decision even if the set of subscribers changed.

The extension [schema guide](../../../packages/maxitor-extension-events/schema/events/README.md) explains partitions, receipts and recovery. The transaction for a plugin's business change is separate. A consumer has no responsibility for building the writer's queue.

## Approve the extension

Review the [wheel and its digest](../../../packages/maxitor-extension-events/README.md) with the same core build that will run it. In the [complete installation profile](../../how-to/run-the-core-locally.md#pin-the-build-and-grant-one-right), place these settings and rights under the verified entry for `events` version `1.1.0`. The numbers below are examples for a test installation.

```yaml
sockets:
  events-accept: [accept, inspect, skip, report]
  core-reads: [version-events, enabled-plugins]
  worker: [deliver]
settings:
  MAXITOR_EVENTS_MAX_BATCH: "100"
  MAXITOR_EVENTS_MAX_PER_SECOND: "1000"
  MAXITOR_EVENTS_KEEP_DELIVERED_DAYS: "7"
  MAXITOR_EVENTS_QUEUE_ALERT_DEPTH: "1000"
  MAXITOR_EVENTS_QUEUE_ALERT_SECONDS: "300"
  MAXITOR_EVENTS_ATTEMPT_ALERT_COUNT: "5"
  MAXITOR_EVENTS_PENDING_ALERT_BYTES: "4194304"
```

The host checks the full grant set. This release runs acceptance, receipt inspection and the two private reads. Worker delivery, manual skip and health reporting remain reserved for the following phases. Setting retention and alarm values prepares the profile for those operations.

All seven settings are decimal strings. The batch limit is at most 100. Retention can be zero. Other limits must be positive, with the pending alert strictly below 8 MiB. The rate applies across processes sharing a writer. HTTP 429 means that the request did not receive a new decision. Retry with the original ids. A registry outage or missing current partition returns HTTP 503. Already confirmed ids remain safe to retry.

The web process stores a SHA-256 verifier for each configured installer, runner and worker key in [platform storage](../../../packages/maxitor/maxitor-core/schema/platform/README.md). The issuer and the acceptance route check revocation. Restarting with the same digest preserves a revocation. Rotate by updating the owning process's protected key file and the corresponding verifier in web configuration, then restart the services. See the [process settings](../../../specs/091-plugin-events/contracts/operations.md#operator-settings). The web signing key stays in web.

## Verify locally

Follow the [package review](../../../packages/maxitor-extension-events/README.md#review-the-wheel) and [writer exercise](../../../specs/091-plugin-events/quickstart.md#phase-3-writer-recovery). The PostgreSQL tests use an isolated temporary database and run the package's own migration. They require Docker and do not use an existing organization.
