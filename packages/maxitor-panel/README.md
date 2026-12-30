# @maxitor/panel

What a Maxitor plugin's page draws with in the core's right panel. The core draws the frame — the tree, the top row and the panel's field of dots — and lays the plugin's page over the field in a transparent frame; this package is the page's side of that: its document, the panel protocol, its router and address parameters, the canvas and the common content.

The protocol and the address are described in [the plugin concept, section 7](../../docs/plugins/concept.md); the tutorial builds a page with this package in [chapter 7](../../docs/plugins/tutorial/07-a-place-in-the-tree.md).

The [Core API reference](../../docs/plugins/core-api.md) lists the browser and backend contracts. [Core and plugin responsibilities](../../docs/plugins/responsibilities.md) explains who owns each decision. For feedback inside a page, call `const notify = useNotify()` in the component and `notify("Draft saved")` after the action succeeds. The frame supplies the source, placement, deduplication and close button.

## The page's document

```tsx
// web/app/layout.tsx of a plugin
import { PanelDocument } from "@maxitor/panel";

export default function RootLayout({ children }) {
  return <PanelDocument build="0.8.0">{children}</PanelDocument>;
}
```

`PanelDocument` renders `<html>` and `<body>` with a transparent background and `@maxitor/tokens`, and says `panel.ready` to the core once the page is mounted.

The [design system](../../docs/design-system/README.md) demonstrates the controls with sample data. An ordinary page keeps the reader's card preference for the session. A catalog example can pass `persistCardPreference={false}` to [PanelDocument](src/PanelDocument.tsx) to leave the workspace preference untouched. Using the prop requires Maxitor 4.29.0 or later.

## Reading the address and changing it

```tsx
"use client";
import { PanelPage, usePanelQuery, usePanelRouter } from "@maxitor/panel";

export function Notes() {
  const { view = "cards", at } = usePanelQuery();   // at: the moment, an opaque string; absent means now
  const router = usePanelRouter();
  return (
    <PanelPage title="Notes">
      <button onClick={() => router.push({ query: { view: "table" } })}>Table</button>
    </PanelPage>
  );
}
```

| Export | What it does |
|---|---|
| `PanelDocument` | the page's document and the protocol's listener |
| `PanelPage {title, filters, layers, bar, actions, history, stepper, onMilestoneAction}` | the shell: the root of every page, which draws the page's controls from what it gives and writes them into the address, and gives the core the page's history, format 2 — `read`, `bars`, `milestones`, `card`, `kinds`, `small`, `flag`, `compare`, `actions` ([the history of a page](../../docs/plugins/history.md)) — without it the page is offered one moment only; in a comparison its corner holds `stepper` first; an action on a milestone stands there exactly on it; its title goes to the top row and the browser tab |
| `usePanelRouter()` | `push` adds one history entry to the window's address, `replace` changes it in place; a change of `at`, `mode`, `from` or a `_…` name is refused |
| `usePanelQuery()` | the page's parameters, `at` among them when a moment is chosen |
| `usePanelPath()` | the page's path inside its plugin, without the organization |
| `useWatermark(listener)` | called when "now" moved: a page without `at` reads again |
| `useOpenPanel()` | asks the host to check the current tab, source and destination before opening the page |
| `usePageUnavailable()` | reports a confirmed loss of access to the current page and its exact item keys |
| `momentFrom(query)` | the moment of a server component's `searchParams`, or `null` for now |
| `MaxitorCanvas {bounds}`, `useCanvas()` | the canvas: moving and zooming, fit, the field of dots, the camera; its zoom stands first in the shell's bottom bar |
| `Icon`, `hasIcon` | the shell's icon set, which every control draws with |
| `LAYER`, `PAINT`, `isReserved` | the layer pills' and the paint switch's parameters, and the core's names |
| `Card` | a card of content, drawn with the tokens; `mx-cards` lays cards in a grid |
| `DataTable {name, rows, total, columns, rowKey, anchor, change, at}` | a list lying whole on the canvas: a card at full length, only the rows in view drawn, its head sticking to the top of the view; a column's `kind` is text, mono, number, date, person or status; alone on a page it lays its own canvas |
| `openDateRangePicker(options)`, `openDatePicker(options)` | the date pickers: `{anchor, unit, min, max, value, presets}`; they answer the choice as the address writes it, or `null` |
| `readRange`, `writeRange`, `inRange`, `readNumbers`, `numberIn` | a range filter's address value, and whether a date or a number lies in it |
| `usePanelHidden(anchors)` | tells the core what the page's filters hide now (`panel.hidden`) |
| `EmptyState {title}` | what a page shows when it has nothing to show: a dashed card with a title and a line, never bare text |
| `useMoment()` | the page's context: `at`, `against`, `side`, `milestone`; a page draws one canvas from it, never knowing how many panels there are |
| `useCounts(counts)`, `useChangeStep(listener)`, `useBackToNow()` | the comparison's counts for the pill (`panel.counts`), Shift + ↑ ↓ as `panel.step`, and now asked for (`panel.now`) |
| `PersonDisk {name, colour}` | a person: a disk of their palette colour with their initials, as a table's person cell and an Authors filter draw them |
| `StatusDisk {fill, sign, className?, label?}` | the graph viewer's production SVG for status filters and state counts; `fill` may be a CSS palette variable; an optional `label` names a standalone icon |
| `changeFilterRows(present)` | the four rows of Changes with labels, colours, signs and absence flags; absence never removes a sign |
| `ChangeStepper {entries, position, onGo}`, `DiffCard {target, at, beside, onClose}`, `StatusIcon {status}`, `VersionsBetween {items}` | what a page compares with, ported from the graph viewer: the stepper with its list grouped, the card of one change — standing beside the element `beside` names, as the graph viewer's does —, the disk of a change, what lies between A and B |
| `data-change`, `data-paint`, `data-room-anchor` | a comparison's halo under an element that changed and the fading of the rest while the changes paint; an element's anchor, which the canvas reports under the pointer and lights or brings into view when the core asks |
| `pageMessage`, `coreMessage`, `trusted` | the protocol's shape checks, for whoever speaks it by hand |

A page builds its view from its address only: on the server from `searchParams`, after a change from the new address. It never answers a change of address it did not ask for.

Use `StatusIcon` for a comparison status, `StatusDisk` for a custom palette colour and `changeFilterRows(compared.status.values())` for the Changes filter. They use the same SVG as the graph viewer. A sign in a CSS circle, a plain coloured status disk or a private SVG copy is not an alternative. The panel test run checks the repository for retired renderers and stale standalone mockups; the core browser walk checks actual Draft and Published filter rows.

Standalone mockup tree icons also come from the core's `treeMarks.tsx`: run `node scripts/sync-mockup-icons.mjs --write` from the repository root after changing them. Without `--write`, the command and the panel tests reject older redraws. The core browser walk inspects visible SVG geometry, image loading and Changes signs after each scenario, including nested plugin frames. The complete named-screen audit and scale regressions are recorded in [the verification report](../../specs/079-time-scale/verification.md).

### When a selected item disappears

Call `const unavailable = usePageUnavailable()` once at the top of the page component. When your backend definitively denies the current `/summary/7` with template `/summary/{item_id}`, call `unavailable({item_id: "7"})`. Include all inherited keys. Use `unavailable({})` on a page with no keys. Ignore failures from other items, old requests, partial lists and timeouts.

The hook sends `panel.pageUnavailable` with the owner-relative path. The host checks the sending window, origin and active selection, then asks the core about the current page. A confirmed refusal removes both sides of a comparison and provides a link back to the organization. A temporary outage offers Retry. Older panels continue to use gateway checks and refreshed tree data.

## The shell

Every page's root is `PanelPage`. A page gives it what it offers now, as data, and the shell draws each part in its place, the same for every plugin, and writes its value into the address:

```tsx
<PanelPage
  title="Notes"
  filters={[{ title: "Author", param: "author", rows: authors.map((a) => ({ key: a.key, label: a.title })) }]}
  bar={[{ kind: "choice", param: "view", default: "cards", options: [
    { value: "cards", title: "Cards", icon: "cards" },
    { value: "table", title: "Table", icon: "table" },
  ] }]}
>
  <NotesView notes={notes} />
</PanelPage>
```

| Part | Place | Address |
|---|---|---|
| `filters` | top left: an accordion of three kinds of section — a choice (a long one with a search and "N more"), a text, a range of numbers or dates — and the paint switch when two sections paint; a sheet from below on a phone | a choice's rows switched on, absent when all are; a text's words; a range's `from..to`; `paint` |
| `layers` | top centre: one chosen, an icon and a count each | `layer` |
| `bar` | bottom left, after the canvas's zoom: a choice, buttons, a switch, each behind a hairline | a choice's own parameter |
| `actions` | top right, bottom right on a phone; only at now | — |

A server page gives filters, layers and choices as plain data; a button, a switch and an action carry a function, and come from a client component. On a phone the shell folds every part the same way for every plugin. `panel.ready` says the page renders the shell, with its version; the core marks a page that does not.

## Installing it

Inside this repository the core's application and the plugin template take the package by path, installed as a copy (`install-links=true` in their `.npmrc`): a linked package would look for React beside itself. After changing the package, remove `node_modules/@maxitor` and run `npm install` again in the application that uses it: npm keeps a copy until then.

### Stable form typography on the canvas

`MaxitorCanvas` accepts an optional `initialCamera: {x, y, zoom}`. Supplying it disables automatic fitting on content changes; the user can still pan, zoom and Fit. Administration starts at zoom 1 with space for the shell controls. Put editing forms in `Dialog`, whose portal stays outside the transformed scene. `heading={false}` suppresses the shell heading when existing content already supplies its own heading; keep the dialog title for its accessible name.

### Shared action buttons

Use `Button` from `@maxitor/panel` for card actions and form controls. The shell's `Actions` uses the same primitive. Keep contextual actions beside their record and register page-wide actions with `PanelPage`; sharing a component does not move an action.

```tsx
<Button variant="primary" disabled={busy} onClick={save}>Save</Button>
<Button onClick={cancel}>Cancel</Button>
```

The default type is `button`; specify `type="submit"` for form submission. Variants are `secondary` (default), `primary`, `danger`, `link` and `icon`. Give icon-only controls an accessible label. Native button attributes and handlers pass through. Labels use 14px text; phone touch targets are at least 44px, except inline links. Standalone mockups receive the same stylesheet through `scripts/sync-admin-canvas.mjs`.

The page layer selector uses `.mx-layer-pill`; `.mx-pill` belongs to the core time scale. Keep these CSS namespaces separate when embedding the panel and core in one document.

### Page choices through the core layer API

Declare page choices with `PanelPage.layers`. The shell renders them at the top centre, outside the transformed canvas, and owns selection and URL writes. Do not render a separate pill group in page content.

```tsx
<PanelPage title="Plugins" layers={{
  param: "tab", label: "Plugin views", default: "market",
  options: [
    { value: "installed", label: "Installed", count: 1 },
    { value: "market", label: "Marketplace", count: 6 },
  ],
}}>
  <MaxitorCanvas bounds={bounds}>{content}</MaxitorCanvas>
</PanelPage>
```

Choosing Installed writes `?tab=installed`; choosing Marketplace omits the default parameter. The page reads the selection with `usePanelQuery()`. Without `param`, the existing `layer` parameter is used. Without `label`, the accessible group name is Layer. Reserved core parameters remain protected by the panel router.

One native radio button is selected and in the tab order. Left/Right wrap, Home/End select the first/last option, and focus follows selection. Zero counts remain visible; omitted counts stay empty. Options may omit icons: text-only choices retain their labels and 44px touch targets on phones. Existing drawing layers keep their icons and compact phone appearance.

Panning and zooming change content only; the controls keep their screen coordinates and text size. Administration retains 14px labels and 11px counts and starts content below the shell controls. The standalone mockup synchronizer copies the same production pill appearance and shell placement rules.


## Following and unsaved changes

Start with the [two-tab walkthrough](../../docs/plugins/tutorial/12-presence-and-following.md). The host owns the visit, camera, pointer colours, click feedback and passive window layer. The plugin owns its records and must enforce edits on the server. See the [core API](../../docs/plugins/core-api.md#follow-support-and-record-access) and [responsibilities](../../docs/plugins/responsibilities.md). A mounted panel alone cannot certify the plugin’s write protection.

Import `useTabReadOnly`, `useFollowEditor` and `tabWriteHeaders` from `@maxitor/panel/collaboration`. Apply read-only state alongside the page's ordinary permissions. Register a dirty editor with a save function that resolves to true only after the mutation succeeds, and a discard function that clears its local draft. Include the tab headers on page-data writes. The frame requests readiness over its private channel before joining a leader. Draft recovery stays in the author's tab. The core recognizes standard dialogs, menus and named controls in same-origin frames, including previously installed builds. Use native field types and accessible labels. Mark private controls or containers with `data-follow-private`. The core sends a passive preview of ordinary input and checks record access for controls inside `data-room-anchor`. For a custom authorized renderer, a page can publish its dialog anchor with `useSharedDialog` and its declared ordinary fields with `useSharedDialogFields`. Render the remote form inert and apply preview values directly during rendering.

Pages using `MaxitorCanvas` participate in camera following automatically. The canvas sends its absolute zoom, the exact CSS position of the scene origin, the viewport size and the scene point at its centre. A previous panel can still use the centre and viewport. The receiver reproduces the same top-left scene point and scale as the standalone ERD. Layer choices stay centred on the leader's panel width until Stop restores local placement. Each side of a comparison has its own camera. Opening a dialog or scrolling its contents keeps the camera attached.

### Window previews

The frame uses `@maxitor/panel/windows` to observe its own panel document and draw a passive window stack. A normal `Dialog`, HTML dialog, open popover, ARIA dialog, menu, tooltip or listbox participates automatically. An installed older build needs no socket client or new callback. The renderer keeps the original pane coordinates, the scroll position and the controls' geometry when the viewer resizes. A smaller viewport clips the scene. A record dialog with a local renderer continues reading the viewer’s permitted data.

For a private confirmation use `<Dialog followPrivate title={title} onClose={close}>…</Dialog>`. This excludes the entire window from Follow, including its position and size. Marking an individual input private excludes just that input.

For a custom surface, identify the window and any public captions explicitly.

```tsx
<section data-follow-window="dialog" aria-label="Compose">
  <p data-follow-text="">Enter a subject before sending.</p>
  <label>Subject<input /></label>
  <div data-follow-private="">{privateHistory}</div>
</section>
```

Use `data-follow-text` only on the element containing the short public label. A custom window can also use `data-follow-window="menu"`. The panel keeps ordinary typed values separate from appearance. It creates inert controls with no submit handlers. A browser file picker, arbitrary HTML, media, SVG drawings and content of another browsing context are outside the generic preview. For data-dependent details, use a viewer-authorized renderer. Place password and verification fields inside a private container if their purpose is not apparent from the native type, autocomplete or label.

For older applications the host can recognize fixed help text by an exact match to public UI literals in already cached, immutable bundles of the same page. It uses a cache-only read and never executes the asset. A missing match leaves the space blank. The [window contract](../../specs/088-presence-following/contracts/panel.md#window-layout-v1) describes limits and an example.

For a dialog that the viewer’s page renders locally, use `useSharedDialogInputs(anchor)` to read authorized text and `passiveInput(following, input?.focusScroll)` from `@maxitor/panel/windows` to preserve the visible segment. Set `data-follow-fields="controlled"` on the local field group. Derive validation from the displayed value. Keep the local draft separate. Standard captured dialogs need no integration.

### Cards at shared anchors

A page can pass `readCard(anchor, kind)` to `PanelPage`. Return a title and optional detail from the viewer’s visible records for this side and moment. Return `null` for a private, filtered or unknown anchor. Mark the corresponding element with `data-room-anchor`. Hover, keyboard focus or a tap opens its tooltip. An anchored `DiffCard` publishes the card identity while open. Each tab controls its personal cards in the bottom toolbar. Changing that switch applies to both comparison panes. The leader’s enabled cards use the viewer’s own reader.

### Recovering an editor after a hand-over

For each writable editor, call `usePrivateDraft(id, dirty, value, restore)` from `@maxitor/panel/collaboration`. Use a stable record-specific ID, a structured-cloneable value covering the entire form and a callback that restores local state. Hide the editor while `useTabReadOnly()` is true. Set `draftRecovery` on the page's `PanelDocument` once every editor participates. The frame captures the open editors before following the new leader's navigation. The tab retains their snapshots in memory for the original binding, page, moment and comparison pane. Reopening the editor with ordinary permissions restores its fields. Closing or reloading the tab ends that recovery session.

## Pointers in a following group

A canvas can mark a visible record with `data-room-anchor`. The core checks whether each participant may read that record in the current pane and at the selected moment. The panel places the peer’s pointer at the same fractions of the record’s width and height, including after a local zoom. If the record is hidden or outside the canvas, the camera stays where the viewer put it. The frame observes the whole mounted pane, including canvas backgrounds, table borders, headings, controls and dialogs. A point on the canvas uses scene coordinates. A fixed control uses panel pixels. An off-screen point shows the person’s initials at the edge. A live pane renews the position every four seconds. Stale reports expire after ten seconds. Leaving the pane or group clears the marker.

## Showing a colleague's selection

The host uses the installed panel's `data-room-anchor` elements. A primary click highlights a readable record for both people. A drag keeps the selection. A click on empty space clears it. If the page manages selection, use `aria-selected` on the item. The host observes that state without clicking anything or writing selection values into the viewer's page.

Use a native `<details><summary>Legend</summary>…</details>` for a disclosure. A button named **Legend** with `aria-expanded` and `aria-controls` also works. For another label, put `data-follow-legend` on the disclosure control. The viewer displays their own legend content. Private regions and records stay outside shared legends. The core owns tree expansion, the time-scale legend, click rings and the message explaining why a followed tab stays on the leader's page.
