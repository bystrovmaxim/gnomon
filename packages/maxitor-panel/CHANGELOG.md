# Changelog of @maxitor/panel

## 0.21.0 — 2026-12-30 15:54

### Added

For an isolated preview, pass `persistCardPreference={false}` to `PanelDocument`. Ordinary pages keep the reader's card setting for the session.

### Fixed

The dotted background follows the camera. A projected drawing supplies its own dots without a second layer. Closing a picker, filter sheet or change list with Escape restores keyboard focus. The panel reports its package version in `panel.ready`.

## 0.20.0 — 2026-12-29 18:01

### Changed

The panel preserves the shell's `_installation_<name>` address fields during navigation. A page left open before removal cannot silently start editing the replacement installation. Open the replacement from the current navigation tree. Plugins using the panel router inherit this behavior with Maxitor 4.28. A dialog with `followPrivate` keeps its contents and dimensions out of Follow, so a private confirmation cannot resize another person’s window.

## 0.19.0 — 2026-12-18 06:20

### Added

A page can [report a lost item](README.md#when-a-selected-item-disappears) with `usePageUnavailable()`. The host checks the current path and item before acting on `panel.pageUnavailable`. When access has ended, the host clears the page and both comparison frames. Temporary outages offer Retry. ([#142](https://github.com/bystrovmaxim/gnomon/issues/142))

## 0.18.0 — 2026-12-18 02:04

### Added

Pages with a drawing can pass a `CanvasProjection` to `MaxitorCanvas` to share pan, zoom and fit through the panel. A drawing section puts its controls in the existing bottom bar. Use `useTabReadOnly` and `usePersonalCards` to respect Follow and the reader's card preference.

### Changed

`changeFilterRows` keeps the sign of every change kind visible, including absent kinds. Existing imports from `@maxitor/panel` still work.

## 0.17.1 — 2026-12-14 17:41

The frame can give group pointers the same palette colours as the people in its header. Selection outlines, edge markers, click rings and editor focus use the shared design tokens. Window previews omit fully transparent backgrounds. ([#76](https://github.com/bystrovmaxim/gnomon/issues/76))

Centred dialogs keep their one-pixel borders sharp as the presenter types or resizes the window. Pages using `Dialog` get this behaviour from the shared stylesheet.

## 0.17.0 — 2026-12-14 17:05

A page can call `useNotify()` to show a short message in the workspace. The frame identifies the sender, keeps one copy of each open message and gives the reader a close button. Messages stay in the current tab.

## 0.16.0 — 2026-12-14 16:09

A colleague can see the selected record, an open legend and two rings where the presenter pressed. The shared frame handles ordinary anchored records in installed panels, including panels that capture the mouse to pan. Moving the view preserves the selection. The viewer's own controls stay untouched.

## 0.15.1 — 2026-12-14 15:37

A colleague’s pointer stays in view over tables, controls and dialog fields. When the point falls outside the panel, an arrow shows where to look. The panel preserves the exact camera position and zoom when the viewer returns to the leader. A shared editor keeps its text, focus outline and visible portion while the viewer’s own keyboard focus stays in place.

## 0.15.0 — 2026-12-13 17:16

A colleague following a page can see a menu open over a dialog and return to the same point in the form when it closes. The frame uses the shared panel library to reproduce the window positions, scroll and permitted input across different window sizes. Standard controls in installed builds work without a plugin update. Custom surfaces can mark a window, public caption or private area in their HTML.

## 0.14.0 — 2026-12-13 16:14

Shared canvases reproduce the leader’s viewport origin and can display pointers over empty space. Pages can publish a dialog and its permitted form fields to render a read-only preview for followers. ([#76](https://github.com/bystrovmaxim/gnomon/issues/76))

## 0.13.0 — 2026-12-12 22:25

Participating canvases display each peer’s pointer at the same spot within a readable record. Each comparison pane positions its cursors using its own zoom and scroll. A stationary pointer disappears after ten seconds. ([#76](https://github.com/bystrovmaxim/gnomon/issues/76))

## 0.12.0 — 2026-12-12 21:28

Pages can register a private editor snapshot for leadership hand-over. The original tab retains the fields across panel navigation and restores them when the user reopens the editor with ordinary permissions. ([#76](https://github.com/bystrovmaxim/gnomon/issues/76))

## 0.11.0 — 2026-12-12 21:13

Pages can register a reader for anchored cards. A person can hover, focus a record or tap it to see a tooltip and use the bottom-toolbar switch to control personal cards across both comparison panes. An open change card shares its anchor. The viewer’s page supplies the contents. ([#76](https://github.com/bystrovmaxim/gnomon/issues/76))

## 0.10.0 — 2026-12-12 20:52

The shared canvas reports its centre in scene coordinates and its zoom. A frame can use these values to show the same location on a different-sized screen. Moving an attached canvas by hand detaches it from the leader. ([#76](https://github.com/bystrovmaxim/gnomon/issues/76))

## 0.9.0 — 2026-12-12 20:08

A page can read its tab’s editing state, send its bound write context and register an unsaved editor. Before following, the frame waits for the page to save or discard its draft. Cancel and a failed save leave the draft open. ([#76](https://github.com/bystrovmaxim/gnomon/issues/76))

## 0.8.0 — 2026-11-19 18:20

`PanelPage.layers` now accepts an optional query `param` and accessible `label` for page choices such as Users or Marketplace. The core shell creates the pills at its fixed top-centre position, outside the canvas, and owns URL selection and keyboard navigation. Options without icons keep their labels and 44px touch targets on phones; drawing layers retain their existing `layer` parameter, icons and compact phone appearance. Panning and zooming move the content while the controls stay in place. Standalone prototypes share the production styles and shell placement.

The `panel.ready` handshake reports 0.8.0, matching the installed package version.

## 0.7.1 — 2026-11-19

The page layer selector has its own CSS class, so its fixed positioning no longer moves the core Now control out of the header. Desktop and phone time controls keep their intended slot, and standalone mockup shell styles use the same separation.

The shared Button supplies native, non-submitting controls for card actions, form confirmations and shell actions. Its variants share focus, disabled and phone touch-target styling; standalone mockups consume the same stylesheet.

Canvas pages can supply an initial camera to keep content updates from silently refitting text. Shared dialogs can omit a duplicate visible heading while retaining their accessible title. Administration mockups share typography guards across all style scopes.

Status and author disks retain a white separation ring and thin outer contour in filters and cards, with initials preserved. Status signs use centred SVG geometry instead of a font baseline. Status filters and change cards draw the graph viewer's production SVG through `StatusDisk` and `StatusIcon`. `changeFilterRows` supplies all four comparison statuses with their signs, including absent statuses, so a Changes filter cannot silently become four plain coloured circles. The old CSS/text disks are removed, and the panel tests check applications and standalone mockups for retired renderers and drift. A second guard keeps standalone tree icons aligned with the core and checks that syncing cannot mistake stroke width or child geometry for icon dimensions.

## 0.7.0

What a page compares with and how it sets the time scale up (#98). History format 2: `PageHistory` gains `kinds` — `{ tone, look, lead, term, def }` each —, `small`, `flag` and `actions` on a milestone, and `checkHistory` refuses by name a kind of words the core does not draw, more than 12 kinds, a promise longer than 160 characters and an action naming an undeclared kind; `legend` leaves. `@maxitor/panel/history` gives the answers' shapes — `Bar`, `Milestone`, `CardBlock` — and `acceptMilestones`, which drops and names a milestone of an undeclared kind, a small point without `small` and a flag without `flag`. The page's context: `panel.location` carries `against`, `side` and `milestone`, read with `useMoment()`; `useCounts` sends the pill a comparison's counts, `useChangeStep` takes Shift + ↑ ↓ as `panel.step`, `useBackToNow` asks for now with `panel.now`, and Shift + an arrow pressed in a page goes to the core as `panel.keys`. The canvas answers by anchors — the chain of `data-room-anchor` under the pointer as `panel.pointer`, a click as `panel.choose`, `panel.mark` and `panel.bring` lit and brought into view with a glide, answered by `panel.shown` — and `bring(anchor)` brings a page's own step to the middle. `ChangeStepper`, `DiffCard`, `StatusIcon` and `VersionsBetween`, ported from the graph viewer; `marks.css` lights an element another panel points at; a table's row carries its change; `PanelPage` takes `stepper` and `onMilestoneAction` and puts the stepper first in its corner in a comparison and an action on a milestone exactly on it. `PersonDisk` draws a person as a table's person cell does, and `DiffCard` given `beside` stands beside that element as the graph viewer's card does, following it while the camera brings it. `PanelPage` without a history says it offers no comparison, so a comparison carried from another page is not kept on it. The canvas's field of dots stands still under the picture, as the ERD's, and a faded element under the pointer or lit from the other panel is drawn whole. ([#98](https://github.com/bystrovmaxim/gnomon/issues/98))

## 0.6.0

`Dialog` is a page's dialog over the canvas, a sheet from below on a phone: a page places nothing fixed of its own, so writing and asking happen in the shell's dialog. ([#102](https://github.com/bystrovmaxim/gnomon/issues/102))

## 0.5.0

`PanelPage` takes `history` — `read`, `bars`, `milestones`, `card`, `compare`, `legend` — and sends it as `panel.history`; `checkHistory` is the core's check of its names against a version's actions and comparisons, `NO_HISTORY` what a page without one is offered. `panel.ready` and `PanelDocument` carry no `surface`: every page lies on the canvas. ([#116](https://github.com/bystrovmaxim/gnomon/issues/116))

## 0.4.0

A list lies whole on the canvas: `DataTable` is a card at its full length, moved and zoomed by the camera, with no scroll of its own and no pages; only the rows in view are drawn, the canvas knows every row's place by its anchor, and the head — the list's name, how many rows pass of how many, the column names — sticks to the top of the view. A column has a kind of cell: text, mono, number, date, person, status. The filters come in three kinds: a choice (more than eight values get a search, the first eight and "N more"), a text, and a range of numbers or dates written `from..to`; on a phone they are one button opening a sheet from below. `openDateRangePicker` and `openDatePicker` are the date pickers a page calls like functions: ready stretches, fields that take typing, dates that move with today, two months and wheels, Cancel and Apply; sheets from below on a phone. `usePanelHidden` tells the core what the filters hide (`panel.hidden`). The canvas fits its scene once it has a size, and on a phone keeps it clear of the Filters button at the top. ([#115](https://github.com/bystrovmaxim/gnomon/issues/115))

## 0.3.0

The shell looks as the mockup of spec 074 and maxitor-web draw it: the filters are 148 px wide whatever their padding, each section's title has its arrow, a row's disk may carry a `mark` — a person's initials — and a row switched off is faint; the bottom bar is flat, zoom in, zoom out, fit and the percentage in that order. `EmptyState` is what a page shows when it has nothing to show, and `mx-cards` lays cards in a grid.

## 0.2.0

`PanelPage` is the shell of every page. A page gives it its filters, its layer pills, the sections of its bottom bar and its actions as data, and the shell draws them in the same places for every plugin — made from maxitor-web's filter panel, mode pill and zoom bar — and writes each into the address: a filter lists the rows switched on, a choice drops its default, the layer is `layer`, the paint switch `paint`, and a value the page no longer offers gives way to its default. The actions show only at now. `<MaxitorCanvas>` gives the shell its zoom, which stands first in the bottom bar, and fits its scene clear of the controls. The panel router refuses a change of `at`, `mode`, `from` or a `_…` name. `panel.ready` says whether the page renders the shell, with its version. The shell folds every part the same way on a phone. ([#109](https://github.com/bystrovmaxim/gnomon/issues/109))

## 0.1.0

What a plugin's page needs to live in Maxitor's right panel. `PanelDocument` is the page's document: transparent, so the core's field of dots shows through, with Maxitor's tokens. The panel's router asks the core for one history entry per change and never makes one inside the frame, so Back, Forward, a reload and a link to a colleague all give exactly what was on screen. A page reads its parameters and its moment from its address, rebuilds when the core says the address changed, reads again when "now" moves, sends its title to the top row and may open a page of the core or of a plugin it depends on. `Card` and `DataTable` draw the common content with the tokens.
