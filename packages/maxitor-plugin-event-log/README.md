# Event Log

The [journal guide](../../docs/extensions/events/journal.md) follows four events to four saved rows in Event Log 1.3.0. It runs with Maxitor 4.23.0, SDK 2.1.0 and events 1.4.0. Fields come from the emitting plugin, including new event types. The core contributes metadata only. Inspect the [measured hourly responses](../../docs/extensions/events/journal.md#measure-history) for up to 100000 entries. These API measurements do not measure browser paint.

Event Log is an independent plugin for organization administrators. It displays the core's events and those of enabled plugins, including writers with no public offers. Version 1.4.0 requires Maxitor 4.28, SDK 2.5 and the events extension 1.4 or later in the same major series. An administrator must grant journal access for the exact installation and release. Notes is optional.

[Removing the journal](../../docs/plugins/core-api.md#remove-one-installation) closes its pending deliveries and approval, then erases this organization's managed journal history. A late reply cannot affect a new installation. Reinstalling requires a new approval for the selected package. Removing a writer instead leaves events already saved in the independent journal intact.

## Read an organization's history

Each row shows a readable action, the source and the writing time in your local time zone. Open the row's details to see the exact event name and ID, writer, channel, level and UTC timestamps for writing and saving. If more pages are available, the count describes the events loaded so far.

Open a row to inspect every field sent by that plugin. Field names stay intact. Nested objects and lists display as JSON. Core events carry metadata only.

Notes 0.21.0 reports note creation, editing, deletion, discarding a draft change, publication and rollback. These entries carry no note text, draft contents or revision comments. An edit shows the editor, the item title and a short note id. Its details include the full editor, note and item ids. Names reflect the time of the edit.

Open **Event Log** in the tree. The newest saved events appear first. The bars on **Now** count saved events in each interval. Select a time to see the entries available then. The journal has no milestones. A delayed event retains its source timestamp and appears at the time the journal saved it. A new grant does not backfill a period without approval.

For example, the first entry for an item can show **Payments**. After a rename, the next entry shows **Payments → Billing**. Both still exist. Viewing the journal before the rename leaves the item unchanged. Event Log stores plugin fields with the entry, so later edits and permission changes in the source plugin cannot rewrite the saved values. Earlier entries keep only the information originally received.

## Plugin boundaries

- The [passport](src/maxitor_event_log/maxitor-plugin.yaml) declares one organization receiver. The [worker action](src/maxitor_event_log/actions/organization_event_action.py) commits one immutable entry and the SDK receipt in a single transaction.
- The [reader coordinator](src/maxitor_event_log/journal_auth_coordinator.py) requests fresh approval from the core for every protected read. The [list](src/maxitor_event_log/actions/list_event_entries_action.py) binds its continuation to the active grant, organization and moment.
- The [panel page](web/app/%5Borg%5D/EventLogView.tsx) registers only the [activity bars](web/app/%5Borg%5D/history.ts). The list and the scale use the same [versioned results](src/maxitor_event_log/storage/event_log_storage.py). An uncovered writer appears as a warning.

See [how to read an event on Now](../../docs/extensions/events/index.md#read-a-saved-event-on-now) and the [package checks](../../specs/091-plugin-events/quickstart.md#inspect-the-organization-journal).
