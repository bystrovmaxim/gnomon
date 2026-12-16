# Recording organization events

Maxitor 4.23.0 can accept typed organization events from the core and plugins using SDK 2. The administrator installs the separate [events extension](../../../packages/maxitor-extension-events/README.md) once. A plugin can send events even if it has no database.

In this stage of [#95](https://github.com/bystrovmaxim/gnomon/issues/95), a receipt confirms that PostgreSQL recorded a decision. Subscriber routing, delivery and the Event Log page follow in later phases. The existing Now controls stay unchanged.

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

## Verify locally

Follow the [package review](../../../packages/maxitor-extension-events/README.md#review-the-wheel) and [writer exercise](../../../specs/091-plugin-events/quickstart.md#phase-3-writer-recovery). The PostgreSQL tests use an isolated temporary database and run the package's own migration. They require Docker and do not use an existing organization.
