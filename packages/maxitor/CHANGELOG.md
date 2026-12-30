# Changelog

All notable changes to `maxitor` (until 2.3.0 published as `aoa-maxitor`) are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## 4.29.0 — 2026-12-30 15:54

### Added

Open **Design system** from the account menu or go straight to [the catalog](../../docs/design-system/README.md) at `/design-system` without signing in. Search 166 entries across six groups, try a state on the canvas and share a link. The examples use sample data and leave your workspace alone.

### Fixed

Canvas dots follow each view when you pan and zoom. Closing a picker or change list with Escape returns focus to its control. The catalog demonstrates these interactions with the same components used in Notes and the diagram viewer.

## 4.28.0 — 2026-12-29 18:01

### Added

An organization administrator can now review and permanently remove a plugin in Settings. Disable keeps the data. Remove closes access at confirmation and erases managed rows, drafts and history across verified releases of that installation. The review identifies required plugins, protected links and undelivered events. Other organizations, backups and external stores stay intact.

Use `POST /api/v1/plugins/preview` before `POST /api/v1/plugins/remove`. Track the original `installation_id` through `removing` and `removed`. A new copy has a new ID. Proxy requests for its backend must carry the new view's `installations` binding. The panel preserves the binding for the life of each view.

Apply migration 0016 and pair the core with installer 1.11.0 using the private `MAXITOR_REMOVAL_SOCKET`. The installer resumes unfinished work after restart. At startup the event delivery worker now builds its action graph once. Follow the [operator guide](tools/plugin-installer/README.md#removing-an-organization-plugin) before enabling removal.

## 4.27.0 — 2026-12-20 23:47

### Added

A task can now keep a published note available while the team relies on it. If someone tries to publish a deletion or roll back to a version without the note, Notes keeps the draft and shows the links the editor can inspect. Disabling a plugin preserves its links. The gateway withdraws the old addresses before shutdown, so a quick restart cannot send a new request to a closing port. Once the last release reaches Notes, the editor can publish the same draft again.

Authors declare [protected references](../../docs/plugins/protected-references.md) in plugin passport 7. The core checks access between plugins, and the owner checks its own database before removing an object. The example task editor keeps the card visible in Follow and locks editing until the viewer stops following. Before enabling writes on an existing installation, [verify the existing uses](tools/plugin-installer/README.md#protected-reference-maintenance). An operator can retry unfinished work and release a reservation once its cancellation is proven. The removal check only reports whether an installation can be removed. ([#140](https://github.com/bystrovmaxim/gnomon/issues/140))

## 4.26.0 — 2026-12-20 17:31

### Added

A plugin can now subscribe to public events from an optional provider and work before that provider is installed. For example, a counter can start at zero and begin counting new items when a compatible source joins the organization. It skips anything written during a disconnection. [Check the subscription](README.md#checking-plugin-requirements) with or without the provider's release.

Open **Settings → Plugins → Details** to see which rules are active and why others are waiting. Before disabling a source, Maxitor counts the deliveries that would lose access. If three are waiting, the source stays enabled while you [restore the receiver or resolve a failed delivery](../../docs/extensions/events/operations.md#before-disabling-a-source). Review the change again when the queue clears. ([#143](https://github.com/bystrovmaxim/gnomon/issues/143))

## 4.25.0 — 2026-12-18 04:41

### Added

A plugin can now declare an [optional provider in passport 6](../maxitor-plugin-sdk/README.md#checking-an-optional-plugin-dependency) and pass `maxitor plugin check` and installation on its own. Maxitor checks each organization's installed versions separately. If a related installation or approval changes during a build, the installer stops the activation so the administrator can retry. A failed version switch leaves the previous version selected.

In **Settings → Plugins**, open **Details** to see what a plugin can use and which other plugins can use it. The confirmation shows which connections and pages will change. For example, installing [Dashboard](../maxitor-plugin-dashboard/README.md) alongside Notes adds a page under each readable item. Disabling Notes leaves Dashboard's Overview available. Opening Settings while the tab connects now keeps the selected section open when the first list of participants arrives.

A plugin can check [which pages it can attach](maxitor-core/README.md#optional-connections-in-a-workspace) and keep working on its own when a provider disappears. The core verifies the current member, tab and destination before opening a page. A provider checks each delegated call against its current release and the exact request. After a provider returns, a previous credential cannot reopen access.

### Changed

Run `maxitor-core migrate` to apply [plugin migration 0013](maxitor-core/schema/plugins/README.md#optional-plugin-declarations) when upgrading. Existing required dependencies retain their rules. The core accepts plugin passport formats 3–6. Both `maxitor[core]` and `maxitor[plugins]` require SDK 2.2 or later in the 2.x series. ([#142](https://github.com/bystrovmaxim/gnomon/issues/142))

## 4.24.0 — 2026-12-18 02:04

### Added

The local demo marketplace offers **Diagrams A** and **Diagrams B** as separate installations. Each lets members open two graph revisions, compare them with Now and follow another reader. The core web gateway keeps the organization in the URL when a plugin loads a diagram worker.

### Changed

In the viewer, open one collapsed use case domain without expanding the others. Click its heading or use Enter or Space to fold it again. Rooms share the individual exceptions through `boundaries_except`. Existing saved links keep their diagram and comparison order.

## 4.23.0 — 2026-12-16 02:06

### Breaking

Core passport format 1 has been removed from the new toolchain. [Upgrade](../../docs/plugins/compatibility.md#moving-an-installation-to-delivery) the core and tools together with SDK 2.1.0, plugin installer 1.7.0 and runner 1.4.5. Keep the original SDK 1.x tools with Maxitor 4.22.0. Existing format 3 and 4 plugins can still run in their own SDK 1.x environments on 4.23.0.

### Changed

`GET /api/v1/core/passport` now reports format 2, supported plugin SDK majors 1 and 2 and the `InvitationAcceptedEvent` offer on `business/info`. Use the original tools for a format 1 installation. Review its replacement with the new tools before setup.

`maxitor plugin check --event-catalog` checks subscriptions against local writer wheels. The installer saves each reviewed release with its declarations and rejects an incompatible writer update. A journal request requires separate approval for the organization and wheel digest. ([#95](https://github.com/bystrovmaxim/gnomon/issues/95))

### Added

The optional `events-accept` socket connects `POST /api/v1/events/accept` to the approved `events` extension. The core resolves each organization's active subscriptions and journal grant before confirming the new event. The [routing guide](../../docs/extensions/events/index.md) explains how enablement periods, limits and retries affect the result. A writer requests a short-lived credential at `POST /api/v1/gateway/service-token` with `aud=maxitor`. Configure a protected key file for each active core writer. Revoking a process verifier blocks even a previously issued credential. Plugin backends reuse their own service key. The [delivery worker](../../docs/extensions/events/index.md#run-delivery) requests the current backend and a short-lived token for that receiver. The installer adds receipt tables for database subscribers. A plugin without a database receives its own service key. The runner verifies the installed SDK major. During a controlled replacement the installer waits up to `MAXITOR_EVENTS_DRAIN_TIMEOUT_SECONDS` for confirmation and checks pending inputs before switching. In [Settings → Plugins](../../docs/extensions/events/index.md#review-incoming-access), administrators can review current and future event access, approve a specific Event Log release and withdraw it across open tabs. They can also inspect a blocked delivery and stop further attempts for that event. Explicitly authorized operators can diagnose writers from the account menu. The new [Event Log plugin](../maxitor-plugin-event-log/README.md) uses the shared Now controls to show when an organization saved each event. The core checks the current grant and administrator for every read and identifies writers without capture. New plugin version schemas include an organization and time index for history queries. ([#95](https://github.com/bystrovmaxim/gnomon/issues/95))

The [local stand](../../docs/how-to/run-the-core-locally.md) now offers Notes and Event Log separately, even in a populated marketplace. Run `./scripts/core-stand.sh events` to prepare the extension. Settings → Plugins opens on **Installed**. A direct Marketplace link still opens the catalog. An organization administrator reviews the event sources and access to all supplied plugin fields before approving Event Log. The core checks those fields against the writer's declared schema. The journal can show [who edited a note](../../docs/extensions/events/index.md#identify-an-edit-in-notes) without receiving its text. Package identifiers and checksums appear under **Technical details**. Pending deliveries appear in the receiving plugin's details.

## 4.22.1 — 2026-12-16 01:28

### Added

The Maxitor wheel now includes `maxitor/core/event-contract.json` with the core's organization event catalog and graph digest. `graph-builder` reads protocol 2.1 with the base installation. The installer and runner each export a separate typed graph. Only the installer graph lists the deployment action. Public delivery remains disabled. ([#95](https://github.com/bystrovmaxim/gnomon/issues/95))

## 4.22.0 — 2026-12-14 23:11

### Added

Administrators can now select trusted extensions for the whole installation. `maxitor setup --profile` in plugin installer 1.6.0 checks the core manifest, wheel digests, dependencies and approved socket rights before switching releases. A failed preparation leaves the previous selection usable. Each extension gets a PostgreSQL login and private schema. On restart, the core applies pending SQL once and records activation only when all bindings open. A missing enabled extension blocks startup. See the [operator guide](../../docs/how-to/run-the-core-locally.md#run-a-core-extension). ([#127](https://github.com/bystrovmaxim/gnomon/issues/127))

`maxitor extension check` reports the requested settings and permissions offline. The [author tutorial](../../docs/extensions/tutorial/index.md) uses a private version read on a separate test build. The ordinary build has no sockets. Each read needs a live binding, its own grant and an internal role unavailable to user and service tokens.

Plugin passport format 4 can require an extension. Core web 1.21.0 shows the required range and active release or absence. Installed plugins, including disabled ones, block incompatible platform updates. A queued install reports a conflict if the selection changes before it finishes. Format 3 remains supported.

### Changed

Both author checks use the exact target build. Supply `--core-wheel` for a different version. `maxitor plugin check` accepts `--extension` for offline checks. A plugin with no tables may omit the database declaration. A declared schema file is still required.

The service graphs show private access checks and refusal events in Maxitor web 1.28.4, setup in plugin installer 1.6.0 and the plugin requirement relationship in plugin runner 1.4.3.

### Fixed

The time scale keeps a plugin page's history when the panel loads faster than the window changes address. In Notes, a new publication now stays visible on the scale after leaving the draft.

## 4.21.1 — 2026-12-14 17:41

Follow waits on the last permitted page if a plugin returns an invalid protocol version. A valid reply lets the visit continue. The [two-tab example](../../docs/plugins/tutorial/12-presence-and-following.md) shows how the same edit succeeds in an independent tab while the following tab stays read-only. Core web 1.20.1 uses the same colour for a person’s pointer and header circle. Maxitor web 1.28.3 carries the updated service graph. ([#76](https://github.com/bystrovmaxim/gnomon/issues/76))

When someone presents the private plugin form in Yandex Browser or Chrome, a colleague following in Chrome sees the same borders on the release selector and the focused field. The rounded highlight stays sharp as focus moves between the URL and checksum. The [browser checks](../../specs/088-presence-following/quickstart.md#shared-form-checks) compare every pixel at both 1× and 2×.

## 4.21.0 — 2026-12-14 17:05

When a colleague starts following you or takes the lead, a card shows their initials, name and what happened. Reconnecting and refreshing keep the same card until you close it. Maxitor also folds repeated notices saved by earlier versions. The leader’s name sits beside separate Stop and Take lead buttons. On narrow screens both actions share the Following menu. Stopping clears the controls quietly. After a refresh, each panel waits for its canvas to open before applying the leader’s position and zoom. Plugins can use the same cards for their own local messages. The [Core API reference](../../docs/plugins/core-api.md) and [division of responsibilities](../../docs/plugins/responsibilities.md) explain how to use the shared controls and which decisions stay with a plugin.

## 4.20.2 — 2026-12-14 16:42

When you move away from a colleague’s view, the target that brings you back now lines up with the zoom controls and matches their size. It keeps the leader’s colour and leaves room for page actions such as Publish on a phone. The same button returns both sides of a comparison to the leader’s view.

## 4.20.1 — 2026-12-14 16:21

Pressing F5 in either participant's tab now keeps Follow connected when the tab returns within 15 seconds. The viewer continues to receive navigation and camera movements without pressing Follow again. Opening a copy of the page stays independent. Starting Follow while a comparison loads waits for both panels to check for unsaved edits.

## 4.20.0 — 2026-12-14 16:09

Followers can see which record a presenter selected, which branches they opened and where they clicked. Each person sees the records their access allows. Trying to open another section now brings up the presenter's name and a choice to keep following or stop. A follower can still pan and zoom and return to the presenter's view without leaving Follow.

## 4.19.1 — 2026-12-14 15:37

A follower can pan or zoom independently and use one button to catch up with the leader, even after a filter changes in a comparison. Each half returns to its own position. The group can keep pointing at a control or an open form while discussing it. In Plugins, ordinary text, validation hints and scrolling follow the author without creating a draft or sending a change from the viewer’s tab.

## 4.19.0 — 2026-12-13 17:16

Following a colleague now keeps their open panel windows in place as they type, scroll, resize or open another menu. The core checks the layout and each reader’s access before delivery. The observer sees a passive copy. Private invitation history stays with the sender and leaves room for the buttons below it. Older connections still show the form controls.

## 4.18.1 — 2026-12-13 16:14

The header places people to the left of the time scale. Your own circle appears when someone follows you, and each new follower’s name stays visible until you dismiss the notice. Following preserves the leader’s canvas position when either window changes width. Small mouse movements during a click keep the camera attached. The core recognizes standard dialogs and ordinary input in existing panels. A follower can watch a new note or invitation being typed and cleared without submitting a second copy. Password and verification fields stay private. The time scale also shares its legend and hover position. ([#76](https://github.com/bystrovmaxim/gnomon/issues/76))

## 4.18.0 — 2026-12-12 22:25

A following group can point at shared records. The core delivers each position to participating tabs with access to the record. Independent tabs see people in the header and receive zero group positions. On the recorded single-process stand, 1,000 tabs with ten moving pointers stayed connected for ten minutes. The 95th percentile movement-to-display time was 87 ms. Core web is 1.17.0. ([#76](https://github.com/bystrovmaxim/gnomon/issues/76))

## 4.17.0 — 2026-12-12 21:28

A follower can take the lead for the whole group from the header or phone sheet. The previous leader immediately follows with read-only access in that tab. Open administration drafts can be recovered after visiting another page. The group can change leaders again after three seconds. Core web is 1.16.0. ([#76](https://github.com/bystrovmaxim/gnomon/issues/76))

## 4.16.0 — 2026-12-12 21:13

Following now shows the leader’s eligible cards and tooltips beside the corresponding record. A viewer controls personal cards independently. The core asks the data owner which records each person can read at the selected moment and sends only the permitted identities to the following tab. Core web is 1.15.0. ([#76](https://github.com/bystrovmaxim/gnomon/issues/76))

## 4.15.0 — 2026-12-12 20:52

Followers can now pan or zoom independently and return to the leader’s latest view with one button. Page filters and historical navigation continue to follow the leader. Each side of a comparison keeps its own camera, including on a phone. Core web is 1.14.0. ([#76](https://github.com/bystrovmaxim/gnomon/issues/76))

## 4.14.0 — 2026-12-12 20:08

A person can follow a colleague from the organization header. Pages, filters and historical comparisons follow the colleague’s active tab under the viewer’s own permissions. A private section leaves the viewer on the last readable page until navigation can resume. The core protects writes from the following tab, and other tabs keep their ordinary permissions. Core web is 1.13.0. ([#76](https://github.com/bystrovmaxim/gnomon/issues/76))

## 4.13.0 — 2026-12-12 19:30

The organization header now shows the people on the current page. Each person appears once, on the page of their most recently used tab. A brief disconnection keeps their place for 15 seconds. The core checks the current login, organization and page before sending roster updates. When all socket slots are in use, the page still works and the header reconnects automatically. Core web is 1.12.0. ([#76](https://github.com/bystrovmaxim/gnomon/issues/76))

## 4.12.1 — 2026-11-19 18:20

Users, Invitations and History, and Installed and Marketplace declare their choices through `PanelPage.layers`. The core creates and fixes their pills above the canvas; moving or zooming the content leaves the controls and their type sizes unchanged. Selection, counts, search, reload and A/B keep their existing meaning, and an accepted invitation opens its user after switching views. Desktop, touch, keyboard and real pan/zoom regressions cover the live pages, with matching shell placement in the mockups. Core web is 1.11.1, panel 0.8.0 and tokens 0.5.2. ([#130](https://github.com/bystrovmaxim/gnomon/issues/130))

The panel announces version 0.8.0 in `panel.ready`, matching its package metadata.

## 4.12.0 — 2026-11-19

Organizations now invite people by email and manage their membership. Invitations have their own versions and lifecycle: pending, accepted, declined, withdrawn and expired. Acceptance requires the invited email to be confirmed and creates the organization's user once. Letters contain no sign-in link; delivery and invitation storage succeed together. Administrators control who may invite, and switching to administrators only withdraws pending invitations from ordinary users. Sending and resending enforce the documented limits and the default fourteen-day lifetime.

Users can be blocked, unblocked and appointed administrators while the organization always retains one active administrator. A blocked user returns with the same identity and history; no application action removes a user. Job title is optional, separate from access roles, copied from an accepted invitation and editable afterwards. After sign-in, the account returns to its last page at Now unless a waiting invitation or lost access requires choosing an organization.

Organization, Users, Invitations and Plugins share the panel canvas and time scale. Historical reads use the version tables under current administrator access, remain read-only and never expire invitations as a side effect. Now and A/B use the same lists and cards, with changes highlighted. Invitations shows pending responses, History shows completed ones, accepted invitations open their users, and a policy change that withdraws invitations links directly to their history. Counts match filtered rows, status text describes what has happened, and repeated dates and empty headings are gone. On phones, tables retain their columns and font sizes: names and email addresses stay visible while other columns move, and tabs and search travel with the canvas. Multi-user presence and following remain in issue #76.

Cards, dialogs and forms use common core buttons in their contextual positions. Primary actions share the dark appearance, choices use quiet selection styling, and common tokens preserve typography, spacing and phone touch targets. Installed and Marketplace share a three-, two- or one-column grid according to panel width; the bare Plugins address opens Marketplace and an explicit Installed selection survives reload. Status disks use one production SVG across the graph viewer, panel and prototypes, with centered signs, a white gap and an outer contour. Author initials are preserved. Synchronization guards reject old renderers and drifting mockup styles.

The time scale supports horizontal trackpad and touch scrolling, milestone selection, interval movement and crossing A/B boundaries in one continuous gesture sequence. Top and bottom handles select A and B; a click inside the plot moves the nearest boundary. Selection survives closing and reopening. The unfinished bar stops at Now, instructions appear through the information control, and the redundant intermediate-versions block is removed. Publication polling refreshes markers and bars within five seconds; the two-second interval leaves time for requests and rendering. Opening Published immediately after publishing retains its history setup, so its scale is ready without a reload. B follows new publications only while selected as Now; manually selected dates remain fixed, including dates that initially match the newest publication. Timestamp precision is retained through bar requests.

The Now control stays in its header slot with long organization names, paths and comparisons. Root tree entries align with the collapse icon. Entering Notes and returning Back keep its icon and title in place, including in the phone drawer. Regression checks cover these interactions, live refresh across two tabs, comparison data, mobile layouts and the synchronized prototypes. Maxitor is 4.12.0, the core frontend 1.11.0, panel 0.7.1, tokens 0.5.1 and the Notes template 0.15.1; graph-bearing components and the concept model carry their rebuilt versions. ([#13](https://github.com/bystrovmaxim/gnomon/issues/13))

## [Unreleased]

### Added

- **The time scale.** One time control for every page: the pill on the right of the top row, with its arrows, the moment and Now, and the card hanging 11 px under it with the scale — a moment chosen with a click or a handle, written to the address as `at`, kept to the minute — to the second when zoomed below a minute — and never later than the watermark; "now" a green dashed line with the future hatched; presets, a drag across a stretch, the wheel and a pinch to zoom. The open page sets it up through its history, format 2: bars of its changes read in chunks and kept below the watermark, points of its own kinds on a lane, a card of the plugin's blocks, the legend from the setup, the comment of the milestone in force; what a page did not promise is left out and named in the console. Diff and Side by side add `mode` and `from` to the address, A and B being two handles — A's knob on top, B's on the axis, so the two never hide each other; a press on the top edge takes A there and one on the axis B, Shift with a drag between them moves both and Shift outside them centres them on the pointer: the core lays out the panels, gives each page its context, relays Track between them by anchors with its notes, passes Shift + ↑ ↓ on as `panel.step`, and shows the page's counts on the pill. The frame as the graph viewer draws it: the canvas's surface and dots, the tree's Material pictograms, the filters' disks, the account's circle in its colour, the crumbs of the sections entered, Back through the address and absent at the root, the collapsed tree a strip with one button. From now the pill's first step back stands on the newest change, even one made at the watermark itself, so every change can be stood on. The moment and the comparison — `at`, `mode`, `from` — stay with the screen from page to page and from one owner's page to another's, through the tree, Back, the crumbs and a milestone that opens a page. The organization switcher lists the organizations alone; registering one stays in the account's menu. The tree reads its lists again whenever the panel enters or leaves a section, Back included, and the frame is drawn again when a plugin is enabled, disabled or removed in Settings → Plugins, so neither waits for a reload. The plugin runner removes a stopped version's Docker network with its containers, and every network of its own when it starts afresh; a version whose containers are gone but whose network is left is stopped in the next round, and a network Docker cannot make stops the start in Docker's own words — before, every version left a network behind until Docker ran out of them and no plugin could start. The test page's fixtures show bars alone, milestones alone, both, the graph's kinds with small points and flags and an undeclared kind; the browser check walks them. Maxitor 4.11.0, the core's application 1.10.0. ([#98](https://github.com/bystrovmaxim/gnomon/issues/98))

- **A page that loads fast is never taken for silent.** The panel listens for a page's messages from the moment it puts the page's frame in the document, so a plugin page that says it is ready before a busy screen finishes rendering is heard; before, it could be shown as "This page does not answer". ([#122](https://github.com/bystrovmaxim/gnomon/issues/122))

- **A node in the tree opens two ways.** A node says in `navigation.yaml` whether it expands — its children appear under it — or is entered: the left panel then holds only its children, with the node at the head across its width. The frame keeps the levels; the head's arrow is Back, which pops the last entering, keeps what was expanded in the level and opens no page, and the up it was is gone (FR-018 of bystrovmaxim/gnomon#109 amended); the top row's crumbs are built from the entered levels and the open page only, and a crumb steps the panel out to its level. An address names the page alone, so a reload or a link enters every entered node above it. Navigation format 4 adds `opens`, required on every node with children and refused on one without, each refusal naming the node; format 3 is read as it is, every node expanding; the column `opens` arrives with migration `plugins/0008_a_node_opens.sql`. The core's Settings and the template's Notes are entered. Maxitor 4.10.0, the core's application 1.9.0. ([#122](https://github.com/bystrovmaxim/gnomon/issues/122))

- **The template's draft over everyone's published notes.** The plugin template the core is built and checked with has a Draft of each person's own changes and a read-only Published page; its notes change only when a person publishes the whole draft as one revision, overwriting or giving up each conflict with someone else's publication. The core's browser check (`check-core.mjs`) walks the draft's privacy, its states and reverts, publishing with a release, Published's marks and Edit in the draft, and the phone; the builder's npm list adds `diff` for the template's marking of changed words. ([#121](https://github.com/bystrovmaxim/gnomon/issues/121))

- **The template's pages now.** Its notes lie on the canvas as cards or a table; "New note" opens a dialog, a card edits its note through `changed_since` and `deleted` in words, deleting asks once, and a colleague's note appears without a reload when "now" moves, marked new; Published notes shows the revision in force, Draft the changes since it and publishing. The core's browser check walks it on a desktop and a phone. Maxitor 4.8.0, the core's application 1.7.0. ([#102](https://github.com/bystrovmaxim/gnomon/issues/102))
- **A page gives the core its history; navigation.yaml holds the tree only.** `PanelPage` takes a page's history — its reading action, bars, milestones, card, comparisons and legend's words — and sends it as `panel.history` when the page opens and whenever it gives a new one; the core keeps the last for the open page and checks every name against the version's actions and its passport's comparisons, kept when the version is checked (migration `plugins/0007_page_gives_history.sql`; the organization's answer carries them as `histories`), refusing a name that does not hold by name and keeping the rest. Navigation format 3 is the tree only: format 2 and a node declaring `history`, `room` or `controls` are refused, the node named. A room shares no parameter of a page's address, and `surface` is gone: pointers travel on the canvas only. Maxitor 4.7.0, the core's application 1.6.0, `maxitor-web` 1.28.0, the installer 1.5.0 and the runner 1.4.0 for their graph files. ([#116](https://github.com/bystrovmaxim/gnomon/issues/116))
- **The shell's filters in full and lists lying whole on the canvas.** `@maxitor/panel` 0.4.0: a page's list is a card at full length on the canvas, the rows in view drawn and the head sticking; the filters come in three kinds — a choice with a search and "N more", a text, a range of numbers or dates; the date range picker and the date picker open like functions; a sheet from below on a phone. The core keeps a page's hidden anchors (`panel.hidden`); its test page shows a list of 10,000 accounts filtered by every kind at `/w/<code>/core/panel-test/list`; the browser check walks it on a desktop and a phone. Maxitor 4.6.0, the core's application 1.5.0, `@maxitor/tokens` 0.4.0. ([#115](https://github.com/bystrovmaxim/gnomon/issues/115))
- **The core builds every plugin's frontend with its own `@maxitor/panel`.** A plugin's wheel carries its frontend as sources — passport format 3 names their folder in `frontend.source`; format 2, which carried a built site, is refused by name. Before deploying a version the installer builds its frontend in the builder image of the running core, `maxitor-plugin-builder:<core version>`, made once on the host from the `maxitor` package: the lock must match `package.json`, every `@maxitor/*` package becomes the core's own copy, every other package must be on the core's npm list and come from npm, the packages are fetched without running any of the plugin's code and built by `next build` in a container with no network. A version whose build fails is not deployed: the install fails with the first error, such as `app/[org]/page.tsx(12,7): error TS2322: …`, and `FrontendBuildFailedEvent` names the plugin and its version. Builds are kept in `plugins.plugin_build`, one per version and core version. After an upgrade of the core every enabled version is built again in the background while the old builds keep serving; the site moves to the new builds, all at once, only when every one is built (`plugins.frontend_generation`, `FrontendGenerationMovedEvent`), and the runner restarts each frontend on its new image. An author runs the same step with `maxitor plugin build <path> --core <version>`; the local stand lets its installer build the template; CI builds the template with the checkout's core and with the newest release its `requires.maxitor` allows. Maxitor 4.5.0, `maxitor-web` 1.27.0, the installer 1.4.0, the runner 1.3.0. ([#110](https://github.com/bystrovmaxim/gnomon/issues/110))
- **The core's browser check measures the shell.** `check-core.mjs` refuses filters that are not 148 px wide or touch the page's content, and expects the zoom first in the bottom bar as the mockup orders it; Next.js's development badge is off, so it covers neither the tree's foot nor the bar. Maxitor 4.4.2 with the core's application 1.4.1.
- **Every page draws its controls in the shell of `@maxitor/panel`.** The core draws nothing over the right panel: `Controls` and its styles are gone, and so is a node's `controls` — the core reads navigation format 2 only and refuses format 1 by name, migration `plugins/0004_plugin_node_no_controls.sql` drops the column from `plugin_node` and its versions, and the organization's tree answers no `controls`. The frame refuses a page's change of `at`, `mode`, `from` or a `_…` name and a parameter named like a path parameter, and marks a page whose `panel.ready` says it has no shell with a red strip when `NEXT_PUBLIC_MAXITOR_MARK_UNFRAMED=1` (the local stand sets it) or in development. The tree's head has collapse and up. The panel's test page shows a drawing in the shell at `/w/<code>/core/panel-test/drawing` and a page without the shell at `/w/<code>/core/panel-test/unframed`. The core's application 1.4.0, `maxitor-web` 1.26.0, the installer 1.3.0 and the runner 1.2.0 for their graph files. ([#109](https://github.com/bystrovmaxim/gnomon/issues/109))
- **The frame every plugin lives in.** An organization's screen at `/w/<code>` is the core's frame: the tree on the left, the top row with the organization, the path and the person, and the right panel, a grey field with dots. The tree is the core's own `navigation.yaml` (Settings → Plugins, now at `/w/<code>/core/settings/plugins`; the old address leads there) and every node of the plugins enabled in the organization: a version's nodes are read when it is checked into `plugins.plugin_node`, and installing or enabling a plugin refuses it with `navigation` when its nodes would not hold — attached to a plugin it does not depend on, to a node that is not there, or using a parameter nothing above defines; a version whose list or filter reads no action of its wheel is rejected. `GET /api/v1/organizations/{code}` answers the tree filtered by the person's roles and the plugins in dependency order; a list node's records load through the gateway at the panel's moment, 50 at a time. A plugin's page opens in a transparent frame over the panel and talks to the core by the panel protocol: one history entry per change in the window's address, the page told when the address or "now" moves (`GET /api/v1/organizations/{code}/watermark`, which a plugin's change now moves too). The core draws a page's mode pill, view switch, filters and legend from its `controls`, the same everywhere; administrators have a test page of the panel at `/w/<code>/core/panel-test`. The gateway sends a plugin's page opened by itself to its panel address, lets only the site frame it, and serves the page's own scripts. A plugin runner has a name, `MAXITOR_RUNNER_NAME`, and starts and removes only its own containers and networks, so two stands share a host. ([#74](https://github.com/bystrovmaxim/gnomon/issues/74))
- **Plugins run, behind one site with one sign-in.** A new process, `maxitor-plugin-runner` (`pip install "maxitor[plugin-runner]"`), keeps every plugin version that some organization has enabled running in Docker containers of its own: images built once from the version's wheel, a backend and, when the wheel carries its pages, a frontend, each as an unprivileged user with no capabilities, a read-only file system, limits of memory, CPU and processes, a network of its version's own and its port on `127.0.0.1` only. A plugin reads neither another plugin's password nor anything of the core's settings. A container that exits is started again after a growing pause; a version no organization runs is removed. The core's application is the gateway: a request to `/p/<name>/**` passes only for an active member of the organization of its address, to a plugin enabled there, and reaches the plugin without the core's cookies, with a token the core signed for that plugin alone — `EdDSA`, 60 seconds, the person, the organization and the person's role in the core, `member` or `administrator`. Plugins check it by the core's JWKS, `GET /api/v1/jwks`. A plugin calls a plugin it depends on through the gateway as the same person, and works with no person by the service key its version gets on deployment. New settings: `MAXITOR_GATEWAY_KEY_FILE` for the core, and for the runner `MAXITOR_PLUGIN_GATEWAY_URL`, `MAXITOR_PLUGIN_DB_ADDRESS`, `MAXITOR_PLUGIN_DB_CONTAINER`, `MAXITOR_PLUGIN_FIND_LINKS`, `MAXITOR_PLUGIN_MEMORY`, `MAXITOR_PLUGIN_CPUS`. A plugin declares no roles of its own any more: its passport's `roles` and a node's role other than `member` or `administrator` are refused. ([#75](https://github.com/bystrovmaxim/gnomon/issues/75))
- **Plugins in an organization.** An organization's administrator opens Settings at the foot of its tree → Plugins (`/w/<code>/settings/plugins`): the installed plugins and the marketplace, one search over both with a count on each tab, a plugin's details, installing with its checks, disabling and enabling — each refused, with the plugins in the way named, when it would leave an enabled plugin without what it needs — a failed install retried or dropped, and a private plugin added by a release's Package URL and `sha256` or by uploading its wheel, which no other organization sees. Everyone else gets 404 there. The core's backend answers `GET /api/v1/organizations/{code}/plugins`, `GET /api/v1/organizations/{code}/plugins/{passport_id}` and `POST /api/v1/plugins/{install,retry,drop,disable,enable,private,private/upload}`; `GET /api/v1/organizations/{code}` also answers the enabled plugins with their sections, which the tree shows. ([#82](https://github.com/bystrovmaxim/gnomon/issues/82))
- **The core's domain `plugins`** in a schema of its own: a plugin of the marketplace, its versions with their dependencies and navigation sections, and a plugin in an organization, every table versioned, every line a typed event. ([#82](https://github.com/bystrovmaxim/gnomon/issues/82))
- **`maxitor-plugin-installer`** (`pip install "maxitor[plugin-installer]"`): a process of its own, the only holder of the role `maxitor_installer`'s password. It checks a version — download, `sha256`, passport 2, `schema.yaml`, the core's range — and deploys it once for all of Maxitor in one transaction: the schema `<name>_<x>_<y>_<z>`, the user `plg_<name>_<x>_<y>_<z>` with a SCRAM verifier, the tables with their version tables, the keys to the core, the rights; the plain password only in the version's `plugin.env`. `add-version` and `add-wheel` fill the marketplace. ([#82](https://github.com/bystrovmaxim/gnomon/issues/82))
- **What a plugin needs of the core comes through functions**: `change_time`, `watermark`, `is_member`, `member_organization` and `member_name` of the schema `organization`, executable by the group `maxitor_plugin` only. A version's user sees nothing else: no core table, no other schema, nothing in `public`. ([#82](https://github.com/bystrovmaxim/gnomon/issues/82))

### Changed

- **The core's browser check walks a plugin's items through the gateway.** `check-core.mjs` adds an item to the plugin template, finds it in the list the tree's list node reads, is refused a title already taken, renames the item and reads the old title at the earlier moment, and is refused a note on an item that does not exist. It reads the template's version from its passport, so a new template does not break it. ([#103](https://github.com/bystrovmaxim/gnomon/issues/103))
- **The administrator's `bootstrap.sql`** also creates `maxitor_installer` (`CREATEROLE`, `CREATE` on the database; psql variable `installer_password`), the group `maxitor_plugin` and the schema `plugins`; a database made by the earlier script needs these three before `maxitor-core migrate`. New settings: `MAXITOR_WHEEL_STORE`, `MAXITOR_WHEEL_MAX_BYTES`, `MAXITOR_SCHEMA_PLUGINS`. The core reads plugin passport 2 and `schema.yaml` format 1, no longer passport 1. ([#82](https://github.com/bystrovmaxim/gnomon/issues/82))
- **maxitor-web 1.23.0**: its graph shows the core's domain `plugins` and the installer.
- **maxitor-web 1.24.0**: its graph shows the runner, the gateway's actions and the core's plugin tokens. ([#75](https://github.com/bystrovmaxim/gnomon/issues/75))

### Changed

- **Maxitor has a repository of its own**, [bystrovmaxim/gnomon](https://github.com/bystrovmaxim/gnomon), with the Open Gnomon Protocol beside it. The package, its commands and its extras are unchanged; the GitHub Action of `graph-builder` is now `bystrovmaxim/gnomon/packages/maxitor/tools/graph-builder@maxitor-v<version>`, and the setup skill installs from this repository.

### Fixed

- **A plugin that cannot be built says why, and the local stand builds it against the checkout's wheels.** The runner builds an image with plain progress and reports the first error of the step that failed — `The images of io.github.bystrovmaxim.notes 0.9.0 could not be built: ERROR: Could not find a version that satisfies the requirement maxitor-plugin-sdk<2,>=1.5 (from versions: 1.4.0)` — where it used to report Docker Desktop's `View build details` link. `scripts/core-stand.sh up` builds the wheels plugins take from `.core-stand/find-links` — AOA's and `maxitor-plugin-sdk` — from the checkout on every start, so a stand folder brought to a newer `main` no longer keeps `maxitor-plugin-sdk` 1.4.0 for a template that needs 1.5; its Python processes write their output unbuffered, so the runner's warnings reach a log file at once. Maxitor 4.4.1. ([#112](https://github.com/bystrovmaxim/gnomon/issues/112))
- **A domain's ERD frames only its own resources.** In the physical view the ERD of one domain drew a frame for every resource of the model — on the AOA demo 29, almost all of them empty — though a resource that keeps none of the domain's tables has nothing to do with it. It now frames only the resources that keep the domain's tables or their 1-hop neighbours, and its Resources filter lists the same; the ERD of all domains still frames every resource, an empty one too. ([#78](https://github.com/bystrovmaxim/gnomon/issues/78))

### Added

- **The ERD has a logical view and a physical one.** A pill at the top of the ERD switches between them, each with what it frames counted beside it, and the address keeps the choice as `model=logical` or `model=physical`. The logical view shows what the business is made of: a frame per domain, its entities and the relations between them, and nothing about databases. The physical view shows where the data lies: a frame per resource of the model — one that keeps nothing too, empty — with a frame inside it for each domain whose entities it keeps. An entity kept in several databases is drawn in each, marked `×2` or more, its copies joined by a dashed line, and hovering one lights them all; a relation is drawn between every pair of copies, dashed where it crosses from one database to another, since only an action can join that data; entities kept nowhere gather under **Not stored**. A table's card names its domain and every resource that keeps it, comparing two versions marks a table whose set of resources changed, and a room shares the view. The data source is gone from every screen with **Boundary**, which the physical view replaces; an old address that still carries them opens as if it did not. A graph older than protocol 1.6 does not say where entities lie, so its Physical half is disabled and says why. Maxitor itself now runs on the AOA where a resource is a database: its graph store lists the entity it builds, and every resource is named by its kind. ([#67](https://github.com/bystrovmaxim/gnomon/issues/67))
- **Protocol 2.0: a resource names its entities.** The graph builder and the comparison read graphs of protocol 2.0, in which a resource — a database — names each entity it keeps by a `resource_entity` edge, and there is no data source; every 1.x version is read as before. Maxitor's store keeps one table of links from a resource to the entities it keeps, filled from a 2.0 graph directly and from the `entity_resource` edges of a 1.6–1.8 graph turned around, so the ERD's resources and contours look the same at any of these versions; where several resources keep one entity, the ERD draws it in the first by id. Maxitor reads no data source any more: a graph of 1.7–1.8 opens as one of 1.6 would, without the Data sources sections, the outer contours and the ERD per data source and per resource, and `list-entities` names no data source. The constitution's data-model rules say the same (version 1.5.0): a resource is a database and names its entities, a relation may join entities of any resources, and the pool is the application's choice.
- **Contours are easier to use.** The control that folds a contour stays 16 pixels on screen at any zoom, takes a click over a wider area and says "Fold" or "Unfold"; on a folded box it stands beside the box, clear of its name. Resting on a resource contour or a folded box opens a card like a table's: the icon the full graph draws — the full graph now draws a data source with an icon and colour of its own —, the name, where it lives, its description and the tables it holds, folded at first. A room shares the hover and the card of a folded box and of a line between folded boxes, and Side by side passes such a line to the other half by its two ends. Moving the diagram no longer makes the fields lag behind their tables.
- **The ERD follows the logical data model.** A graph of protocol 1.8 relates entities of any databases, and every resource that stores an entity names its data source. With Boundary on, a relation line may now leave a data source's contour for another's, so the reader sees which parts of the model live in which store and which relations join two stores — on the AOA demo, the billing warehouse's chargeback ticket points at the shop database's order, and hovering the warehouse's contour lights that line. "No data source" appears only for graphs of 1.6–1.7. Maxitor's own model follows the rules too: its graph rows live in `GraphDataSource`, the DuckDB kept in its process, and its own graph is 1.8. Maxitor builds on AOA `c879d38d`, and the constitution's rules 24, 25 and 26 say the data model is logical (version 1.4.0).
- **The ERD shows where each entity is stored.** A graph of protocol 1.6 says which resource — a database, for one — stores each entity, and AOA keeps every relation inside one resource, so the tables of a resource are the whole data model of that store. The filter panel gains a **Resources** section, shown even for one resource; switching one off hides its tables. **Boundary**, beside 1-hop, draws each resource's tables inside one rounded contour with the resource's name in its header, and a specialization block inside its contour; it starts on. The gear shift paints by resource too. A resource's colour comes from the server and depends on the graph alone, so it is the same on every diagram and for everyone in a room, and a room shares the resources switched off, Boundary and the paint; the address carries them (`off_resources`, `boundary`, `paint=resources`). A table's card reads `Resource: <name>`. In a comparison a table counts as changed by its resource only when both versions name one and they differ, so comparing a 1.5 graph with a 1.6 one marks nothing. `list-entities` gives each entity `resource_id` and `resource_label` and lists the graph's `resources` with their colours. A graph older than 1.6 looks as before. Maxitor's own entity, `NodeCoreEntity`, is stored by `DuckDBGraphResource`, and Maxitor builds on AOA `537c61d4`.
- **Data source contours read, copy, fold, and have a place of their own.** On the ERD with Boundary on, a data source's name is written once, in its contour's header, and clicking a resource's or a data source's name copies it. Every contour folds into one box with a click on the faint minus in its corner: the box names what it holds, a table still drawn keeps a line of its own for each relation to it, and the relations between two folded boxes become one line, wider with their number and plated with it (`×3`); hovering that line lists its relations, clicking it unfolds both ends. The folded contours travel in the address (`folded`) and a room shares them, as it now also shares Boundary, the resources and data sources switched off, and painting by them. The left panel gains **Data sources**, after Domains, for a graph that has one: each data source holds the ERD of the whole data source and one per resource, and **No data source** one per resource that names none; such an ERD draws exactly the tables stored there (`data_source=` / `resource=` in the address).
- **Hovering a resource contour shows what the resource links to.** On the ERD with Boundary on, resting the pointer on a resource contour's border or name lights every line from one of its tables to a table of another resource, keeps the tables at both ends bright, widens the border, and dims everything else — everything, when the resource has no such line. The hover label is the resource's full id, and a room shares the hover, so a follower sees the same lines lit.
- **The ERD shows the databases resources share.** A graph of protocol 1.7 says which resources work with one database — its data source — and AOA keeps every relation inside one data source, or inside one resource that names none. With Boundary on, the resources of one data source are drawn inside one outer dashed contour headed by the data source's name, so a relation between tables of two resources of one database stays inside it. The filter panel gains a **Data sources** section — one row per data source of the diagram and one **No data source** row — shown only when the diagram has one; a Resources row names its data source beside it. The gear shift paints by data source, in a colour the server gives from the graph alone. A table's card reads `Resource: <name> · Data source: <name>`. The data sources switched off are a page setting a room shares and the address carries (`off_data_sources`). `list-entities` gives each resource its `data_source_id` and lists the graph's `data_sources` with their colours. A graph of 1.0–1.6 looks as before. Maxitor builds on AOA `9bd61c82`, and the constitution's resource rules 24, 26 and 53 cover the data source (version 1.3.0).
- **The logical data model**: the graph builder and the comparison read graphs of protocol 1.8, in which a relation may join entities of any data sources and every resource that stores an entity names its data source, so a graph written at 1.8 is checked and compared.
- **Resources that share a store**: the graph builder and the comparison read graphs of protocol 1.7, which adds the node `DataSource` and the edge `resource_data_source` from a resource to it, so a graph written at 1.7 is checked and compared.
- **Where an entity is stored**: the graph builder and the comparison read graphs of protocol 1.6, which adds the edge `entity_resource` from an entity to its resource, so a graph written at 1.6 is checked and opens in Maxitor.
- **A cache stored entity by entity**: Maxitor reads graphs of protocol 1.5 — the `Cache` kind `entity_key` and the edge `@cache_entity_key`. The graph builder and the comparison read 1.5 as well.
- **The cache in the graph**: Maxitor reads graphs of protocol 1.4 — the `Cache` node of each cache declaration, drawn with a glyph and colour of its own, and the edges `@cache_key`, `@cache_read`, `@cache_write`, `@cache_invalidate`, `caches` and `invalidates`. The graph builder and the comparison read 1.4 as well.

### Changed

- **Loading a graph returns its text, not the DuckDB graph**: `LoadAOAServiceAction` downloads, checks and summarizes a service's graph, and its Result carries the graph's JSON text; the server builds the DuckDB graph from that text. A Result holds only values with a JSON form, and AOA's graph build now refuses one that does not. A broken graph still fails the load as before.

### Added

- **`repo-graph-port` follows a moved file**: when the folder of a graph file or a version file moves, the port asks git where the file was and reads each older version there, so the history keeps everything before the move — for a public link too. `graph_file_before` and `version_file_before` remain for a move git cannot see.
- **A history is called by what you opened**: the folder that holds its graph file, or the repository for a graph at its root, instead of the repository for every graph in it; a private history keeps its id. The name heads the version picker, titles the tab and stands in Recent; rest on it to read its full path, click it to copy the path.
- **Maxitor explores events step by step.** The Events pages open on one layer — every domain, every event, or every action that emits, as a pill at the top chooses — and you follow the graph link by link through ports, each showing what it leads to and how many. A domain tells how many events its vocabulary holds (an empty vocabulary is still one), or how many it emits without one; its actions port shows all its actions, so you see what events do not cover yet. A path passes each kind once: the second layer leads on to the kind not yet on the path, and the third joins back to what is already on the screen, so from an event you reach the actions of a domain and see which of them emit it. Filters fit what is on the screen — domains, coverage, the standing of events, kinds of method, actions with or without events — and any of them can paint it. Rest on a line to read its method, on an event to read its fields, producers and domains. A comparison of two versions paints the changes and counts them on closed ports, so none hides behind one; the address keeps what you opened.
- **Maxitor opens a graph's history** served by `repo-graph-port` and shows any version: a version button and a picker with a time axis — its handle dragged to a version in One as in Diff — of merged pull requests, direct pushes, open pull requests by review state and Live; version numbers from tags, release flags, a card per point with who made and merged it, its size and its graph change; the address bar carries the key, so copying it shares the view. `repo-graph-port` adds each version's contribution and graph change, pull requests read from merge commits, and the open pull requests.
- **`repo-graph-port`**, a service that reads a graph's history from its repository: versions with their pull requests, tags and releases, and any version's graph; read keys for private repositories through a GitHub App, links for public ones, GitHub's webhooks, and without them a fetch on read once ten minutes have passed. `pip install "maxitor[repo-graph-port]"`, command `repo-graph-port`.

### Changed — breaking

- **The GitHub Action is at `packages/maxitor/tools/graph-builder`** (was `tools/graph_builder`); the folders of Maxitor's parts are `maxitor-web`, `tools/repo-graph-port` and `tools/graph-builder`. Imports, commands and extras are unchanged.
- **The setup skill sets up versions and graphs**, either or both, and audits the project on every run; release tags are no longer required.
- **The setup skill is `aoa-graph-builder-setup`** (was `graph-builder-setup`): after its survey it asks one question at a time, with options — where each graph goes, how CI checks every graph, which check run writes them — then shows one table of what is and what will change and goes on only with the user's consent; it proposes a workflow when the project has no CI, and pins a commit until a release exists.
- **The web part is `front`**: extra `front` (was `viewer`), command `maxitor` (was `maxitor-api`), import `maxitor.front` (was `maxitor.viewer`).

## [3.0.0] – 2026-10-29

### Changed — breaking

- **One package, `maxitor`, with parts chosen by extras.** `pip install maxitor` is the `graph-builder` command alone (no AOA, no server); `maxitor[viewer]` adds the app; `maxitor[all]` both. Until 2.3.0 the app was `aoa-maxitor`, and the command was `maxitor-gnomon` 0.1.0.
- **Imports**: the app is `maxitor.viewer` (was `aoa.maxitor`), the command `maxitor.graph_builder` (was `maxitor_gnomon`).
- **The command** is `graph-builder` (was `gnomon`), its config `graph-builder.toml` with `graph_builder = "1.0"` (was `gnomon.toml` with `gnomon = "1.0"`), its skill `graph-builder-setup` (was `gnomon-setup`). Graph files are unchanged.
- **The CI step** is `uses: bystrovmaxim/aoa/packages/maxitor/tools/graph_builder@<ref>`; it no longer installs the project's environment — the steps before it do, in whatever language the project is.
- **The protocol's schemas** live in `packages/open-gnomon-protocol`, a folder with no code; their `$id` is the raw address of each file.

## [2.3.0] – 2026-10-27

### Added

- **Rooms: look at one service together.** **Open room** gives a link; whoever opens it gives a name and joins. Everyone sees the others' pointers on the same spot of the diagram at any zoom, filters and layout modes are shared per page, a click on someone's circle goes to them, and **Follow** keeps your screen where theirs is, at your own zoom and never in a circle. The link is the invitation and names are not verified; a room holds 20 people and ends two minutes after its last person leaves. Rooms run over the WebSocket route `/api/v1/rooms/{room_id}/live`; a proxy in front of Maxitor must pass WebSockets through and keep the page's `Host` (README, *Production*). ([#271](https://github.com/bystrovmaxim/aoa/issues/271))

- **Held graphs stay current.** While someone looks at a graph, Maxitor asks its service whether it changed — every 30 seconds with `ETag` or `Last-Modified`, every 2 minutes by the body's SHA-256 — rebuilds a changed one in the background and swaps it in only after a successful build; a service that is down keeps the graph. Open pages redraw in place. `GET /api/v1/graph-fingerprint` and `GET /api/meta/app-info` are new. ([#271](https://github.com/bystrovmaxim/aoa/issues/271))

- **The same layout everywhere**, proven in the check run across Chromium, Firefox and WebKit and two screen sizes; a remembered full-graph arrangement is laid out once more. ERD tables take the new style, and the left panel shows a project link and the running version. ([#271](https://github.com/bystrovmaxim/aoa/issues/271))

### Changed

- **A built graph stays until `MAXITOR_MAX_GRAPHS` is reached.** The idle removal and `MAXITOR_GRAPH_IDLE_SECONDS` are gone. `MAXITOR_ROOM_ORIGINS` lists extra browser origins allowed to join a room. Requires `aoa-fastapi-adapter` 1.3.0 or later. ([#271](https://github.com/bystrovmaxim/aoa/issues/271))

## [2.2.0] – 2026-10-27

### Added

- **Entity kinds come from the graph, and the ERD filters by them.** A graph names the kinds it holds and the name of each, and Maxitor keeps no list of its own: it shows whatever the graph says, calls an unnamed kind by its word with a capital letter, and lists an entity with no kind as unknown, so older graphs still open. `GET /api/v1/list-entity-kinds` returns the kinds of the loaded source. The ERD's one filter panel folds Domains and Kinds, one section open at a time, and each row hides or shows its tables; each table's header carries its kind's icon. ([#239](https://github.com/bystrovmaxim/aoa/issues/239))

- **Every line between two tables on screen is drawn, and every association is one line.** A line no longer goes missing when its two ends are neighbours or come from two domains shown together. A relation and its declared inverse are one line with `source_field` and `target_field`, drawn with a bar for one end, a crow's foot for many, and the field name at each side. `list-entities` also returns the request-wide relations list, and hovering a line marks the fields at both ends while clicking a table or field name copies it. ([#239](https://github.com/bystrovmaxim/aoa/issues/239))

### Changed

- **A relation field's type is the target table's name.** The `FK -> ` prefix is gone, and a dictionary field's type no longer repeats the dictionary's name after an arrow: the line says it. The eighth domain colour is orange instead of grey, which is left to entity kinds. ([#239](https://github.com/bystrovmaxim/aoa/issues/239))

## [2.0.0] – 2026-10-26

### Breaking changes

- **Every graph read names its source.** `GET /api/v1/*` and `GET /api/sidebar` require `?source=<graph-json URL>`; a read without it answers `400` naming the missing parameter, and the sidebar no longer answers an empty payload when nothing is loaded. `POST /api/load` now rebuilds the source it names instead of loading one graph for the whole process, and `GET /api/health` also reports `graphs_held`, `builds_running` and `builds_queued`. ([#214](https://github.com/bystrovmaxim/aoa/issues/214))

### Added

- **One graph per source.** The process keeps one built graph per AOA service: a cold read builds it once, repeat reads cost nothing, an unread graph is removed after an hour, at most 50 are held and at most 4 builds run at once. Deep links still open the graph they name in one step, a new "Reload from service" button rebuilds only the open source, and a busy server is retried by the page instead of being reported as a broken service. ([#214](https://github.com/bystrovmaxim/aoa/issues/214))

### Changed

- **Dictionary cards show their fields, not their values.** An entity diagram no longer draws a row for every value a dictionary declares: the card is the dictionary's name and its own fields, with the arrows that reach it and nothing in place of the values. A region catalogue of ninety-three entries stops deciding how tall a domain's drawing is. The graph export and the entity endpoint keep every value with its code, label and descriptive properties, and a saved graph renders without a rebuild. ([#265](https://github.com/bystrovmaxim/aoa/issues/265))

- **Dictionary references connect entity cards.** Graph imports carry catalogue values and field hints beside the relation to a dictionary card. Newly rebuilt complete selections use ordinary association edges; earlier exports may contain special reference edges. The current query duplicates the retained dictionary field row and synthesized FK row for the ordinary-association form; row merging has not been delivered. See the [reproduction](https://github.com/bystrovmaxim/aoa/blob/main/docs/reports/complete-relationship-verification.md#dictionary-fields-in-maxitor) before relying on one row per field. ([#256](https://github.com/bystrovmaxim/aoa/issues/256))

- **Dictionary cards emphasize human labels** — Value rows print labels and descriptive properties, while codes remain in tooltips. The inherited code and display-name fields are omitted from ordinary dictionary field rows; other entity fields are preserved. Existing reference payloads retain their codes. See the [diagram guide](https://github.com/bystrovmaxim/aoa/blob/main/docs/tutorials/step-29-maxitor.md). *The value row described here was removed by the entry above; the field-row rule stands.*

### Changed

- **Dictionary descriptions reach the diagram consistently.** Dictionary cards preserve exported properties, including formatted dates and collection values, as readable text. Specialization groups display one complete label supplied by the server, so the dictionary name no longer appears twice. Existing graph files that already contain these properties need no rebuild. ([#244](https://github.com/bystrovmaxim/aoa/issues/244))
- **Dictionaries are visible in the model.** Entity diagrams show a dictionary’s values, names and descriptive properties inside its card, and identify fields that refer to it. Specialization groups name their dictionary and keep its declared order, without a duplicated selector column on the head. ([#241](https://github.com/bystrovmaxim/aoa/issues/241))
- **The graph carries the meaning of each entity.** Maxitor now preserves the entity kind declared by the model, so graph consumers can distinguish business objects, technical connections, owned parts, specializations and reference values. Regenerate older graph exports before loading them. Automatic hiding of technical connections is not included in this change. ([#210](https://github.com/bystrovmaxim/aoa/issues/210))
- **Lifecycle diagrams use state descriptions.** States now receive human names, an optional display order and optional outline and fill colours from the model. Initial states stay first; without presentation settings, the existing ordering and palette remain. Other domain fields stay available in the full graph rather than being copied into the diagram response. ([#209](https://github.com/bystrovmaxim/aoa/issues/209))

- **A table on the entity diagram is one shape.** The band above a table's fields and the tinted rows that mark its primary and foreign keys used to keep their square corners, so every card wore small tabs where the colour ran past its rounded outline. The colour now follows the outline: the band's upper corners sit on the arcs and a tinted last row follows the lower ones, while the small gap the drawing always left between a fill and the border stays exactly as it was. Everything else about the card is what it was — the outline, the colours, the text, the arrows and the canvas — and the lifecycle and use-case diagrams are untouched. ([#226](https://github.com/bystrovmaxim/aoa/issues/226))

## [1.3.0] – 2026-10-17

### Added

- **Entity specialization in diagrams.** The entity diagram now shows which kinds of details an entity can have: for example, move details or assignment details for an event. Alternatives appear together in a frame, while the field lists their codes and the field that distinguishes them. The frame groups alternatives visually; it does not represent another entity. ([#199](https://github.com/bystrovmaxim/aoa/issues/199))

### Changed

- **The six diagram endpoints declare the one graph they share.** Maxitor keeps one coordinator graph per process — the one `POST /api/load` builds from a service URL — and every diagram endpoint reads it: the domain list, the entity list, the node types, the full graph, the lifecycle automaton and the use-case diagram. That graph is now handed to them as a single shared resource, declared once, instead of as a resource recreated for every request. The declaration and the behaviour finally agree, and a second load still replaces the graph for everyone at once. Once a graph is loaded the endpoints answer exactly what they answered before. Before one is loaded the answers are also unchanged, with a single exception worth knowing: an endpoint that never reads the graph no longer fails merely because nothing is loaded — the entity list asked without a domain filter answers an empty result rather than an error. ([#213](https://github.com/bystrovmaxim/aoa/issues/213))

## [1.1.6] – 2026-07-11

### Added

- **URL deep-linking for the Maxitor SPA.** `?source=<service-url>&view=<full-graph|domain-erd|use-case|lifecycle-fsm>[&domain=|&node=&host=]` loads the given service and lands directly on the given view — `use-case`/`lifecycle-fsm` opened without their qualifier fall back to the first matching sidebar row once it loads. Every subsequent navigation (sidebar click, loading/switching service) pushes a browser history entry and updates the URL, so Back/Forward step through visited diagrams one at a time (reloading the graph server-side if needed) and the current URL is always copy-paste shareable. ([#126](https://github.com/bystrovmaxim/aoa/issues/126))
- **Mobile-responsive layout for the Maxitor SPA.** Below the `sm` breakpoint the sidebar becomes an off-canvas overlay drawer (was a permanent panel eating 48-255px of a narrow viewport) with a menu button to open it and auto-close on diagram selection. ERD/use-case/lifecycle views (Graphviz SVG) gained touch pan and two-finger pinch-zoom — previously mouse-only despite `touchAction: "none"` silently blocking native touch with nothing replacing it; the Full Graph view (G6 canvas) already had native touch support via G6 v5 and needed no change. Zoom toolbar buttons grow from 30px to 44px on mobile to meet minimum touch-target guidance. The "Node types" / "Domains" legend panels, previously pinned open and covering most of a narrow canvas, now start collapsed to a small pill on mobile and expand on tap. ([#125](https://github.com/bystrovmaxim/aoa/issues/125))
- **Copy button on recent service URLs.** Hovering a row in the "AOA Service URL" panel's recent-history list reveals a copy-to-clipboard button (also reachable via keyboard focus), independent of the row's own click-to-load action.

## [1.1.4] – 2026-07-10

### Fixed

- **`GetLifecycleFiniteAutomatonAction` reads FSM from DuckDB instead of local class import.** Previously the action called `importlib.import_module` on the entity class qualname, which fails in standalone deployments (`pip install aoa-maxitor`) where the target service's Python packages are not installed. Rewritten as a five-aspect pipeline — parse interchange id → validate Lifecycle vertex → load states → load transitions → assemble FSM payload — querying the already-loaded DuckDB graph (`lifecycle`, `state`, `lifecycle_contains_state_edges`, `lifecycle_transition_edges` tables); no local entity classes required. Aspect-level unit tests added. ([#101](https://github.com/bystrovmaxim/aoa/issues/101))

## [1.1.3] – 2026-07-09

### Fixed

- **Frontend built with relative API paths.** Removed hardcoded `VITE_MAXITOR_API_BASE_URL=https://aoa.run/maxitor` and `--base=/maxitor/` from CI build; frontend now uses `--base=/` and relative `/api/` paths, making the package deployable at any domain or IP without rebuilding.
- **`LoadAOAServiceAction` accepts arbitrary endpoint URLs.** Previously the URL normalization always appended `/examples/model/graph-json`, making it impossible to load from services with a different path (e.g. `/api/model/graph`). Now any URL with an explicit path is used as-is; the default AOA path is appended only when a bare host URL is supplied.

## [1.1.2] – 2026-07-09

### Changed

- **Dependencies updated to current PyPI releases.** `aoa-action-machine>=1.0.1a0` (was `>=1.0.0a4`), `duckdb>=1.5,<2` (was `>=1.1,<2`), `httpx>=0.28,<1.0` (was `>=0.27,<1.0`).

## [1.1.1] – 2026-07-08

### Fixed

- **Dependency `aoa-action-machine` pinned to non-existent stable version.** Changed `==1.0.0` → `>=1.0.0a4` so the package installs correctly from PyPI where only alpha releases are available. Similarly tightened `aoa-fastapi-adapter>=1.0.0a0` → `>=1.0.0`.

## [1.1.0] – 2026-07-08

### Added

- **Bundled React SPA.** The compiled Vite frontend (`src/aoa/maxitor/static/`) is now included in the wheel via hatchling `artifacts`. `pip install aoa-maxitor` delivers both the API backend and the complete web UI — no Node.js required on the server.
- **`StaticFiles` mount.** `create_app()` now mounts the bundled SPA at `/` (after all API routes) using FastAPI `StaticFiles(html=True)`, enabling SPA client-side routing fallback. The mount is skipped gracefully if the static directory is absent (dev environment without a built frontend).
- **`uvicorn>=0.30` added to runtime dependencies.** Previously an implicit transitive dependency; now declared explicitly so `pip install aoa-maxitor` pulls a working ASGI server.

### Deployment note

The frontend is built with `--base=/maxitor/` and `VITE_MAXITOR_API_BASE_URL=https://aoa.run/maxitor`. Nginx should proxy `location /maxitor/ { proxy_pass http://127.0.0.1:8101/; }` — the prefix is stripped before reaching uvicorn.

## [1.0.1] – 2026-06-27

### Changed

- **Test suite relocated into the package (`packages/aoa-maxitor/tests/`).** Maxitor unit tests moved out of the shared root `tests/maxitor/` into the package's own `tests/` directory, so the package is self-contained: test dependencies are declared in its `[dependency-groups]` dev group and pytest is configured via its own `[tool.pytest.ini_options]` (`testpaths`, `asyncio_mode`, `pythonpath`). The skipped integration test `test_load_aoa_service_action_integration.py` lives in the package alongside the maxitor unit tests (skipped by default — it requires a running `aoa-examples` service). ([#82](https://github.com/bystrovmaxim/aoa/issues/82))

## [1.0.0] – 2026-06-24

### Added

- **`LoadAOAServiceAction` — five-aspect DuckDB loader for the AOA coordinator graph.** Accepts a bare base URL or full endpoint URL; empty/whitespace input rejected by Pydantic. Aspects in order: validate URL format → normalize to canonical `coordinator-json` endpoint → validate HTTP reachability → parse coordinator JSON structure → build `DuckDBGraphResource`. 24 unit tests cover all aspects and Pydantic validation; integration test included but skipped by default (`@pytest.mark.skip`). ([#78](https://github.com/bystrovmaxim/aoa/issues/78))
- **`POST /api/load` — on-demand graph loading endpoint.** Accepts `{"service_url": "..."}`, runs `LoadAOAServiceAction` + `GetLeftMenuSidebarDataAction`, and stores results in `app.state`. The server no longer auto-loads a graph on startup; the graph is loaded only when the user provides a URL. `GET /api/sidebar` returns an empty payload when no graph is loaded. ([#78](https://github.com/bystrovmaxim/aoa/issues/78))
- **Left sidebar: URL input with recent history.** When no graph is loaded, the sidebar shows an `AOA Service URL` text field with an inline load button. The last 10 successfully used URLs are persisted in `localStorage` and shown below the input as a quick-select list. ([#78](https://github.com/bystrovmaxim/aoa/issues/78))
- **Left sidebar: switch-service button.** When a graph is loaded, a thin-stroke swap-arrows icon button appears in the sidebar header next to the collapse toggle. Clicking it clears the loaded graph from local state and returns to the URL input screen. ([#78](https://github.com/bystrovmaxim/aoa/issues/78))

### Changed

- **`GetLeftMenuSidebarDataAction` rewritten as a four-aspect DuckDB pipeline; `networkx` dependency removed.** The action no longer depends on `networkx`. Four `@regular_aspect` methods build sidebar `NodeEntity` lists in stages — level-1 root bucket nodes → level-2 fixed diagram rows → level-2 interchange nodes from DuckDB → level-3 per-domain ERD and per-entity class/lifecycle rows — with a `@summary_aspect` assembling the final `Result`. String helpers `_diagram_view_label` and `_lifecycle_state_machine_row_title` are `@staticmethod` methods on the class; aspect-level unit tests added. Deleted files: `api/session.py`, `node_build.py`, `interchange_demo_coordinator.py`, `model/diagrams/actions/load_graph_action.py`. ([#78](https://github.com/bystrovmaxim/aoa/issues/78))

## maxitor-gnomon

`maxitor-gnomon` joined `maxitor` in 3.0.0 as its `gnomon` part. Its one release, kept here as it was written:

### [0.1.0] – 2026-10-28

#### Added

- **The Open Gnomon Protocol, versions 1.0 and 1.1** — a shared language for describing a project's model as a graph, one JSON Schema per version in `protocol/`; a published version never changes. ([#301](https://github.com/bystrovmaxim/aoa/issues/301))
- **`gnomon write` and `gnomon check`** — each service's model kept in one `graph.json`, rebuilt from the code and checked in CI; a stale file fails with its differences, matched by `id`. **`gnomon validate`** tells a graph from anything else; **`gnomon skill`** prints the setup skill. ([#301](https://github.com/bystrovmaxim/aoa/issues/301))
- **`gnomon.toml`**, the repository's list of graphs, with refusals that name the graph and the field. ([#301](https://github.com/bystrovmaxim/aoa/issues/301))
- **The `gnomon-setup` skill** — connects a project to the protocol: surveys every service, proves its export (adding an exporter where needed), asks, then writes the config, the graphs and the CI check; never commits. ([#301](https://github.com/bystrovmaxim/aoa/issues/301))
