# Changelog — maxitor-plugin-sdk

## 2.5.0 — 2026-12-29 18:01

### Added

Managed plugins can use `CheckInstallationWriteAction` to verify the original installation under the lock used by a write. `ClaimEventAction` lets a subscriber record a receipt in the same transaction as the guarded change. Declare the [write guard](../../docs/plugins/concept.md#guarding-writes), require Maxitor 4.28 and keep the original authority for retries. A stale operation cannot write through a later installation.

## 2.4.0 — 2026-12-20 23:47

### Added

A plugin author can [protect a record another plugin uses](../../docs/plugins/protected-references.md) without adding a foreign key to another database. The owner declares a target and checks removal in the same transaction as the change. The consumer records its intent before reserving the target, confirms a saved link and retries interrupted work. A replacement keeps the previous object protected until release.

Use passport 7 and Maxitor 4.27 or later in the 4.x series. Before switching an existing installation, account for its targets and live links while writes are paused. Plugins that do not use protected references can keep their current declarations. ([#140](https://github.com/bystrovmaxim/gnomon/issues/140))

## 2.3.0 — 2026-12-20 17:31

### Added

In passport 6, a plugin can [name a direct optional event source](README.md#checking-an-optional-event-source) in `events.receives`. With no provider catalog, `maxitor plugin check` checks the receiver and reports `pending`. With a catalog, `review_subscriptions()` reports `compatible` or `incompatible` for each rule and release. List several names together when you need them all. Use separate rules when one event can help on its own. Missing required providers and invalid receivers still fail the check. ([#143](https://github.com/bystrovmaxim/gnomon/issues/143))

## 2.2.0 — 2026-12-18 04:41

### Added

[Plugin passport 6](README.md#checking-an-optional-plugin-dependency) lets authors declare an optional provider by full ID, short name and version range. The SDK checks local navigation, rejects subscriptions to optional providers and reports cycles in the proposed set. Existing passports 3–5 keep their rules. With [GatewayClient.availability](README.md#checking-a-live-connection), a backend can discover a direct connection in the current organization and check which of its pages can attach. Temporary failures carry a retry flag. ([#142](https://github.com/bystrovmaxim/gnomon/issues/142))

## 2.1.0 — 2026-12-17 01:55

### Breaking

SDK 2.1.0 replaces `JournalEvent.detail` with `JournalEvent.fields`. Before switching to events 1.4.0, drain the old deliveries and [migrate the journal receiver](../../docs/plugins/compatibility.md#moving-an-installation-to-delivery) to Event Log 1.3.0 or an equivalent implementation. The new tools require core passport format 2. Use Maxitor 4.23.0 and its installer together.

### Changed

Plugin authors choose which values to include in an organization event. The SDK checks those fields against the writer's catalog even when the event has no ordinary subscribers. [Ordinary subscription rules](../../docs/extensions/events/plugins.md#choose-the-recipients) stay the same. ([#95](https://github.com/bystrovmaxim/gnomon/issues/95))

## 2.0.0 — 2026-12-16 02:06

### Breaking

The SDK 2 tools require a format 2 core passport and verify its event offers against the graph. Keep SDK 1.x with an older core. On Maxitor 4.23.0, existing format 3 and 4 plugins can retain SDK 1.x in their backends. To declare events, use plugin format 5, SDK 2 and an `events` extension requirement. The SDK checks the receiver role, route and typed input for every matching writer release. ([#95](https://github.com/bystrovmaxim/gnomon/issues/95))

### Added

The optional `EventMachine` writer submits typed organization events through the core API. After one second the logger stops waiting for a receipt. The SDK retries the original id while the process lives. A crash before the PostgreSQL commit can lose a notification. Writers provision no queue. The [receiver helpers](README.md#receiving-organization-events) check delivery credentials and commit a subscriber's PostgreSQL change with its receipt. A repeated delivery can then return success without repeating that change. A writer can pause one organization for a controlled upgrade while other organizations continue. The SDK reports [writer health](../../docs/extensions/events/index.md#diagnose-a-writer) to the core even while submissions fail. A health report contains counters, times and an error code. The [managed receiver](README.md#receiving-organization-events) takes the expected release and generation from the runner and verifies the signed organization before opening the subscriber transaction. Event Log also checks current approval with the core. ([#95](https://github.com/bystrovmaxim/gnomon/issues/95))

## 1.12.0 — 2026-12-16 01:28

### Added

Authors can compare two saved `event-contract.json` files with `event_refusals`. Removing a public field or an allowed channel and level pair now identifies both releases and the exact incompatible entry. The SDK validates the complete payload, then selects the fields an older typed receiver understands. A subscriber to all event names retains the full validated payload. ([#95](https://github.com/bystrovmaxim/gnomon/issues/95))

## 1.11.0 — 2026-12-14 23:11

### Added

Authors can validate `maxitor-extension.yaml`, migrations, imports and requested sockets against a chosen build without executing the extension. The SDK also validates the administrator profile, core manifest and selection lock. `decide_grants` counts connection-only requests toward capacity and keeps permissions separate for each caller. ([#127](https://github.com/bystrovmaxim/gnomon/issues/127))

Plugin passport format 4 accepts extension IDs and version ranges. `decide` and `decide_change` take an optional `extensions` inventory. Missing and incompatible releases produce `extension_missing` and `extension_range`. Format 3 still works.

### Changed

`core_target.select_core` reads the matching installation or an explicit wheel, including different builds with the same version. Plugin review accepts older targets without socket catalogs. Extension review requires the selected build's catalog.

## 1.10.2 — 2026-12-14 17:41

`FollowGuard` now refuses a write when the core returns an unexpected response body. An unreadable decision leaves the editor’s data intact and returns `tab_write_refused`. ([#76](https://github.com/bystrovmaxim/gnomon/issues/76))

## 1.10.1 — 2026-12-13 16:14

Navigation validation now directs plugin authors using the retired room entry to the people controls in the organization header. ([#76](https://github.com/bystrovmaxim/gnomon/issues/76))

## 1.10.0 — 2026-12-12 20:08

Plugins can ask the core for the current write permission of a signed user token. The guard preserves the caller’s organization and audience and refuses a mutation when the core cannot confirm permission. ([#76](https://github.com/bystrovmaxim/gnomon/issues/76))

## 1.9.0 — 2026-11-12

History format 2: `history-2.schema.json` replaces `history-1.schema.json`, and `HISTORY_FORMAT` is 2. A milestone names one of the kinds its page declared, with `small`, `flag`, `comment`, `link` and `opens` optional; a card is `{ blocks }` — `line`, `title`, `text`, `fields`, `person`, `chips`, `warn` —, each block of a known shape. `date_bounds` reads a filter's range of dates on the server the way the shell writes it, so a page and its bars choose the same rows. ([#98](https://github.com/bystrovmaxim/gnomon/issues/98))

## 1.8.0 — 2026-11-12

Navigation format 4: `navigation-4.schema.json` is format 3 with `opens` — `expand` or `enter` — how the node opens. `checks` reads formats 3 and 4, refuses a node with children and no `opens` and a node without children that says it, naming the node, and refuses formats 1 and 2 naming format 4. Format 3 is read as it is: every node of it expands. ([#122](https://github.com/bystrovmaxim/gnomon/issues/122))

## 1.7.1 — 2026-11-12

The navigation format's tests name the template's first page `item-draft`, as the template now calls it; the checks are unchanged. ([#121](https://github.com/bystrovmaxim/gnomon/issues/121))

## 1.7.0 — 2026-11-12

Navigation format 3: `navigation-3.schema.json` is format 2 without `room` and `history` — the tree only. `checks` refuses format 2 with `NAVIGATION_FORMAT_2` and a node declaring `history`, `room` or `controls` with `retired_node`, naming the node; the page gives its history in its code, so the check of a page's history in `navigation.yaml` is gone. ([#116](https://github.com/bystrovmaxim/gnomon/issues/116))

## 1.6.0 — 2026-11-12

Passport format 3: `plugin-passport-3.schema.json` is format 2 with `frontend.source` — the folder of the frontend's sources the core builds — in place of `frontend.build`. `checks` refuses format 2 with `PASSPORT_FORMAT_2` and `frontend.build` with `FRONTEND_BUILD`, and a plugin's `web/` without `package.json` or `package-lock.json`. ([#110](https://github.com/bystrovmaxim/gnomon/issues/110))

## 1.5.0 — 2026-11-11

Navigation format 2: `navigation-2.schema.json` is format 1 without `controls`, and `room.shared` may not name `at`, `mode` or `from`; `checks` refuses format 1 with `NAVIGATION_FORMAT_1` and no longer checks controls or their sources — `named_actions` and `source_problems` read list nodes only. `frontend.frontend_problems`, run by `checks`, keeps the shell's boundary in a plugin's `web/`: every `page.tsx` renders `<PanelPage>`, nothing is placed `fixed`, no layer reaches the shell's (30); each refusal names the file and the line. ([#109](https://github.com/bystrovmaxim/gnomon/issues/109))

## 1.4.0 — 2026-11-11

`checks` refuses a `navigation.yaml` whose list node, filter, legend or mode pill reads an action the plugin does not have: every `source` and `counts` names a file `actions/<name>_action.py` or `history/<name>_action.py`. `source_problems`, `named_actions` and `action_names` give the same check to the core. ([#74](https://github.com/bystrovmaxim/gnomon/issues/74))

## 1.3.0 — 2026-11-11

A plugin works with the core's roles as they are. `roles` gives `MemberRole` for every active user of the organization of the address, `AdministratorRole` for its administrators and `ServiceRole` for the plugin's own call with no person, and `CORE_ROLES` for a token coordinator's registry. `checks` refuses a passport that declares `roles` and a node of `navigation.yaml` that asks for anything but `member` or `administrator`. The SDK now needs `aoa-action-machine`. ([#75](https://github.com/bystrovmaxim/gnomon/issues/75))

## 1.2.0 — 2026-11-11

The history contract between a plugin and the core's time scale. `moments` writes the moment condition of versioned storage in its two forms — at a moment and over a stretch — and the moment's string form, so every reading query takes them from one place. `history.bars_of` turns the versions a page's own reading query finds over a stretch into bars of changes: added, changed, removed, as the versions themselves say. The passport gains an optional `history.compare` and each node of `navigation.yaml` an optional `history` (its comparisons, its reading action, bars, milestones and card); `history-1.schema.json` describes the context, bars, milestones and card that pass between the scale and a plugin; and `checks` refuses a page offering more comparisons than its passport or naming a history action the plugin's folder `history/` does not hold. ([#97](https://github.com/bystrovmaxim/gnomon/issues/97))

## 1.1.0 — 2026-11-10 04:30

A plugin declares its tables instead of writing SQL. `plugin-schema-1.schema.json` and `plugin_schema` read and check a plugin's `schema.yaml`: tables, columns with a type from a closed list and `nullable`, keys, indexes, tables of mechanics; an unsafe name or an unknown type is refused before any SQL exists. The plugin passport goes to format 2 (`plugin-passport-2.schema.json`): `backend.migrate` is gone and `database.schema` names `schema.yaml`; `checks` reads passport 2 and checks `schema.yaml`, and passport 1 is no longer read. `core_functions` builds the SQL that calls the core's functions for the change time, the watermark and membership. ([#82](https://github.com/bystrovmaxim/gnomon/issues/82))

## 1.0.0 — 2026-11-10

The first version of the SDK. It takes over from the plugin template the JSON schemas of a plugin's files and the checks of one plugin, so a plugin and Maxitor check the same way. It adds `compat`, the one place that decides whether plugins fit a core and each other: a file format the core does not read, a core outside a plugin's range, two versions of one plugin, a cycle, a plugin built with another major version of the SDK, and a dependency that is missing or broken by an upgrade or a removal. Every refusal names every side of the conflict. The plugin passport gains `sdk`, the major version of this SDK the plugin is built with.
