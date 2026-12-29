# Changelog

## 1.4.0 — 2026-12-29 18:01

### Changed

Event Log checks the installation at the point it saves a delivery. Late replies cannot add rows to a new journal. A removed writer's earlier events stay in an independent journal. Removing the journal erases that organization's managed log and ends its approval. Use Maxitor 4.28 and SDK 2.5 and approve the exact package before receiving events.

## 1.3.0 — 2026-12-17 01:55

### Changed

Open an entry to see every field its plugin sent, including nested values. A [Notes edit](../../docs/extensions/events/journal.md#identify-an-edit-in-notes) shows the editor, item title and short note id in the list. The full ids appear in the details. An administrator must approve the new wheel and field access. [Migrate the previous entries and receipts](../../docs/plugins/compatibility.md#moving-an-installation-to-delivery) before switching. Earlier entries keep their original information. ([#95](https://github.com/bystrovmaxim/gnomon/issues/95))

## 1.2.0 — 2026-12-17 01:19

### Changed

Now shows activity bars without milestones. Each saved event counts once in its interval. Choose a time to read the entries saved by then, or open a row to inspect its details. The scale requests only interval totals from Event Log. ([#95](https://github.com/bystrovmaxim/gnomon/issues/95))

## 1.1.0 — 2026-12-17 01:03

### Changed

The journal shows a readable action, the application and local time for each event. Notes item titles appear beside their source when available. Open the row's details to check the exact writer, event, ID, channel, level and both UTC timestamps. The count distinguishes a single event from multiple events and tells you when older entries remain available. ([#95](https://github.com/bystrovmaxim/gnomon/issues/95))

## 1.0.0 — 2026-12-16

### Added

An organization administrator can approve Event Log for a reviewed release. The page shows events from the core and enabled plugins, including writers added after approval. A Notes rename can show the old and new titles.

Select a point on Now to see the entries available at that time. Each event opens one point when Event Log saves it. A retry keeps that point, and a delayed event leaves earlier views unchanged. See [the journal walkthrough](../../docs/extensions/events/index.md#read-a-saved-event-on-now). ([#95](https://github.com/bystrovmaxim/gnomon/issues/95))
