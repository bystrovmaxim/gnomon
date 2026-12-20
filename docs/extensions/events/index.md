# Recording organization events

Maxitor 4.26.0 can accept typed organization events from the core and plugins using SDK 2. The administrator installs the separate [events extension](../../../packages/maxitor-extension-events/README.md) once. A plugin can send events even if it has no database.

There are two confirmations. `accepted` tells the writer that PostgreSQL recorded the decision and every matching queue entry. Later, each subscriber confirms its own result with `received`. A plugin can be offline between the two. The [Event Log plugin](../../../packages/maxitor-plugin-event-log/README.md) shows saved entries on the existing Now scale.

| I want to | Start here |
| --- | --- |
| Install or upgrade delivery, check which processes need credentials | [Set up the events extension](setup.md) |
| Emit an event, subscribe, handle a repeated delivery | [Write a publisher or receiver](plugins.md) |
| Let a plugin work before a provider is installed | [Choose separate or grouped subscriptions](plugins.md#choose-which-events-must-work-together) |
| Check which events arrive after access returns | [Follow an interruption in coverage](plugins.md#follow-an-interruption-in-coverage) |
| Approve access and inspect a draft edit or past activity | [Read Event Log](journal.md) |
| Diagnose a blocked queue, recover, or review measured limits | [Operate delivery](operations.md) |
| Test the whole path with synthetic organizations | [Prepare a disposable stand](setup.md#run-an-isolated-example), then [run the four steps](journal.md#four-entries-in-atlas) |

```mermaid
flowchart LR
    A[Core or plugin action] --> B[SDK event logger]
    B -->|authenticated request| C[Core API]
    C --> D[events extension]
    D -->|one transaction| Q[(PostgreSQL)]
    Q -->|committed decision| B
    Q --> W[Delivery worker]
    W -->|matched offer| R[Ordinary receiver]
    W -->|separate approval| J[Event Log]
    J --> H[Now and saved history]
```

## Send an event from a plugin

The plugin defines its business fields and emits one typed event with `await box.info(...)`. The [publisher walkthrough](plugins.md#send-an-event-from-a-plugin) follows a real Notes action. The SDK uses the core API. No plugin-owned sender table or event volume is required.

## What leaves the plugin

The [wire example](plugins.md#what-leaves-the-plugin) shows which fields travel. Approval covers every supplied plugin field, even for an event without public offers. Keep private data out of the event type.

## Follow the receipt

A writer can fail after saving a business change but before the core records the event. Read the [confirmation timeline](plugins.md#follow-the-receipt) before choosing a recovery policy.

## Choose the recipients

An ordinary subscription selects public offers of the core or a direct dependency. If your plugin can work alone, declare the provider as optional and list the events you need. For example, an observer can start with a count of zero before anyone installs Notes.

1. [Check the release](setup.md#check-an-optional-subscriber) with an empty catalog. Missing evidence leaves each optional rule pending.
2. [Review access](journal.md#review-incoming-access) when the provider arrives. Each organization chooses its versions and grants. A compatible rule can start receiving events once both plugins are enabled and access is approved.
3. [Follow the queue](operations.md#before-disabling-a-source). The worker delivers eligible events in order across every source of that subscriber in the organization. A new grant covers writes from its start, leaving earlier gaps intact.

### The independent organization journal

A separate grant authorizes the [journal](journal.md) for one organization. Core events expose metadata alone. This grant never broadens ordinary subscriptions.

### Read a saved event on Now

Follow [four events from two plugins and the core](journal.md#four-entries-in-atlas). Change the selected time to inspect earlier rows and return to Now for live activity.

### Identify an edit in Notes

In the [draft edit example](journal.md#identify-an-edit-in-notes) the row identifies the editor, the note and the item that contained it. Notes chooses those fields.

### What an acceptance guarantees

The [PostgreSQL receipt](plugins.md#what-an-acceptance-guarantees) covers the decision and all matching queue entries. A subscriber commits its own result separately.

## Receive one event safely

Use the [SDK receiver](plugins.md#receive-one-event-safely) to commit the result with its receipt. Check [lost replies](plugins.md#when-a-reply-is-lost) and [version switches](operations.md#changing-the-installation) before deploying.

## Approve the extension

Review the [release manifest and exact socket rights](setup.md#approve-the-extension). Platform installation and organization consent are separate steps.

## Run delivery

Start the [supervised worker](setup.md#run-delivery) after the selected web process is ready.

## Review incoming access

[Review the scope in Settings](journal.md#review-incoming-access), including newly enabled plugins, debug events and possible coverage gaps.

## Resolve one failed delivery

[Repair a subscriber or skip one position](operations.md#resolve-one-failed-delivery). A request already dispatched can still complete.

## Diagnose a writer

[Read the operator signals](operations.md#diagnose-a-writer) to distinguish a problem before intake from a pending subscriber.

## Verify locally

For interactive use, start [Maxitor locally](../../how-to/run-the-core-locally.md). For repeatable checks use the separate [installation and upgrade exercise](setup.md#run-an-isolated-example).
