# Event Log

Event Log is an independent plugin for organization administrators. It displays the core's events and those of enabled plugins, including writers with no public offers. It requires Maxitor 4.23, SDK 2 and the events extension. An administrator must grant journal access for the exact installation and release. Notes is optional.

## Read an organization's history

Open **Event Log** in the tree. The newest saved events appear first. Select a point on **Now** to open its card and view the entries available at that moment. A delayed event retains its source timestamp and appears at the time the journal saved it. A new grant does not backfill a period without approval.

For example, the first point for an item can show **Payments**. After a rename, the next entry shows **Payments → Billing**. Both still exist. Looking at the first point leaves the item unchanged. The journal stores reviewed titles and metadata only. Note contents, invitation details and raw payloads stay out of the list and cards.

## Plugin boundaries

- The [passport](src/maxitor_event_log/maxitor-plugin.yaml) declares one organization receiver. The [worker action](src/maxitor_event_log/actions/organization_event_action.py) commits one immutable entry and the SDK receipt in a single transaction.
- The [reader coordinator](src/maxitor_event_log/journal_auth_coordinator.py) requests fresh approval from the core for every protected read. The [list](src/maxitor_event_log/actions/list_event_entries_action.py) binds its continuation to the active grant, organization and moment.
- The [panel page](web/app/%5Borg%5D/EventLogView.tsx) registers the [history actions](web/app/%5Borg%5D/history.ts). The list and the scale use the same [versioned results](src/maxitor_event_log/storage/event_log_storage.py). An uncovered writer appears as a warning.

See [how to read an event on Now](../../docs/extensions/events/index.md#read-a-saved-event-on-now) and the [package checks](../../specs/091-plugin-events/quickstart.md#inspect-the-organization-journal).
