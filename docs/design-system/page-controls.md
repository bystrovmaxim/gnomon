# Page controls

[Design system](README.md) · [Open Page controls in the catalog](http://localhost:3000/design-system#page-controls) · [Review](review.md)

Start with the task. Use a filter to narrow the results, a layer to choose what the page shows, and an action to change something. Put them into the slots in [Placement](placement.md). Keep [cards, lists and warnings](content.md) on the canvas.

Each heading opens a live example. The IDs under **Example states** identify starting points in the [scenario list](../../packages/maxitor/maxitor-core/web/components/design-system/scenarios.ts). When several are available, use **Example state** to switch. **Expand** gives the example the whole window. **Reset** starts it again. Try each interaction with a keyboard and at phone width.

## Build a filter

Suppose the page needs an **Owners** section. Open the choice filter, try searching **Authors** and decide whether owners need the same selection behavior. If they do, supply a `ChoiceFilter` with `title` set to `Owners`, `param` set to `owner` and a row for each owner. Give each row a stable `key` and a readable `label`. A new label needs no new component.

The page reads the selected keys from the query and applies them to its data. With rows `mina` and `sam` in that order, `owner=mina` selects Mina, `owner=` selects nobody and omitting `owner` selects both. Preserve the core’s time and comparison parameters when changing page filters.

### [Filters](http://localhost:3000/design-system#page-controls/filters) · `panel.filters`

Pass the page’s sections to `PanelPage`. The accordion sits at the upper left. Open another section to close the first, or select its title again to collapse it. Scrolling here moves the filters. On a phone, **Filters** shows how many sections have an active parameter. **Done**, Escape and the scrim close the sheet and return focus to **Filters**.

Example states · `default`, `filters`, `empty`, `long`

Source · [Filters.tsx](../../packages/maxitor-panel/src/shell/Filters.tsx) · [types.ts](../../packages/maxitor-panel/src/shell/types.ts) · [shell.css](../../packages/maxitor-panel/src/shell/shell.css) · `@maxitor/panel`

### [Choice filter](http://localhost:3000/design-system#page-controls/choice-filter) · `panel.choice-filter`

Use `ChoiceFilter` for an ordered set of checkboxes. Try **Find an author**, clear the search, then expand the two names after the first eight. Searching changes the visible choices and keeps the selection. `showAll` lets a diagram display every row while retaining search. In **Empty**, use **Clear filters** to recover all ten cards. Check that long names remain readable on a phone.

Example states · `default`, `filters`, `empty`, `long`

Source · [Filters.tsx](../../packages/maxitor-panel/src/shell/Filters.tsx) · [types.ts](../../packages/maxitor-panel/src/shell/types.ts) · [address.ts](../../packages/maxitor-panel/src/shell/address.ts) · `@maxitor/panel`

### [Text filter](http://localhost:3000/design-system#page-controls/text-filter) · `panel.text-filter`

Use a `TextFilter` when the query should search content. Type `handbook` into **Note text**. The field writes the query 400 ms after the last edit. Whitespace alone clears it. Try Back after another search. On a phone, keep the input and **Done** within reach above the keyboard and reopen the sheet to check the saved value.

Example states · `default`, `filters`, `empty`

Source · [Filters.tsx](../../packages/maxitor-panel/src/shell/Filters.tsx) · [types.ts](../../packages/maxitor-panel/src/shell/types.ts) · [shell.css](../../packages/maxitor-panel/src/shell/shell.css) · `@maxitor/panel`

### [Number filter](http://localhost:3000/design-system#page-controls/number-filter) · `panel.number-filter`

Use a numeric `RangeFilter` for inclusive bounds. Enter `3` and `4` in **Minutes** and press Enter or leave the field to commit `3..4`. Clear the upper value to keep `3..`. Invalid bounds drop out. Clearing both removes the parameter. Phone fields request a decimal keyboard.

Example states · `default`, `filters`, `empty`

Source · [Filters.tsx](../../packages/maxitor-panel/src/shell/Filters.tsx) · [types.ts](../../packages/maxitor-panel/src/shell/types.ts) · [address.ts](../../packages/maxitor-panel/src/shell/address.ts) · `@maxitor/panel`

### [Date filter](http://localhost:3000/design-system#page-controls/date-filter) · `panel.date-filter`

Use a date `RangeFilter` for a named column such as **Written** or **Last change**. Open either bound, choose **April review** and apply 25–28 April 2026. Clear one bound to leave the other in force. In Published Notes, send date filters for each compared moment and apply Authors and Changes locally.

Example states · `default`, `filters`, `empty`

Source · [Filters.tsx](../../packages/maxitor-panel/src/shell/Filters.tsx) · [types.ts](../../packages/maxitor-panel/src/shell/types.ts) · [dates.ts](../../packages/maxitor-panel/src/pickers/dates.ts) · [page.tsx](../../packages/maxitor-plugin-template/web/app/[org]/items/[item_id]/published/page.tsx) · `@maxitor/panel`

### [Paint by](http://localhost:3000/design-system#page-controls/paint) · `panel.paint`

Set `paints` on eligible choice sections. With two or more, the switch below Filters chooses which dimension colors the scene. Select **Authors** after **Domains**. The new section opens and the checked rows survive. Set `defaultPaint` if the first eligible section should yield to another. Returning to the default clears `paint`.

Example states · `default`, `filters`, `empty`

Source · [Filters.tsx](../../packages/maxitor-panel/src/shell/Filters.tsx) · [types.ts](../../packages/maxitor-panel/src/shell/types.ts) · [address.ts](../../packages/maxitor-panel/src/shell/address.ts) · [shell.css](../../packages/maxitor-panel/src/shell/shell.css) · `@maxitor/panel`

## Choose a date

Use the picker’s result only after **Apply**. **Cancel** or Escape leaves the previous value intact and returns focus to the opener. An outside press can move focus to another control. On a phone with a picker over Filters, the first Escape returns to the bound and the next closes Filters.

### [Single date](http://localhost:3000/design-system#page-controls/date) · `panel.date`

Call `openDatePicker` with an anchor, the current value and any date limits or presets. Open **Choose date**, select **First publication** and apply it. The single month opens below the anchor or in a phone sheet. A dismissed picker resolves to `null`.

Example states · `default`, `dialog`

Source · [DatePickers.tsx](../../packages/maxitor-panel/src/pickers/DatePickers.tsx) · [dates.ts](../../packages/maxitor-panel/src/pickers/dates.ts) · [pickers.css](../../packages/maxitor-panel/src/pickers/pickers.css) · `@maxitor/panel`

### [Date range](http://localhost:3000/design-system#page-controls/date-range) · `panel.date-range`

Call `openDateRangePicker` when the two bounds belong to one decision. Set **From** and **To**, read the summary, then apply both together. The picker opens beside the anchor when space allows. It shows two months on desktop and one on a phone. An open end is valid.

Example states · `default`, `dialog`

Source · [DatePickers.tsx](../../packages/maxitor-panel/src/pickers/DatePickers.tsx) · [dates.ts](../../packages/maxitor-panel/src/pickers/dates.ts) · [pickers.css](../../packages/maxitor-panel/src/pickers/pickers.css) · `@maxitor/panel`

### [Calendar and month wheels](http://localhost:3000/design-system#page-controls/calendar) · `panel.calendar`

Use the month controls inside either picker. Open the month title to jump by month and year, or type a date and press Enter to finish editing the field. Try a moving bound such as `now-7d` and switch it to a fixed day. Check the first and last permitted dates. Presets form a horizontal strip on a phone.

Example states · `default`, `dialog`

Source · [DatePickers.tsx](../../packages/maxitor-panel/src/pickers/DatePickers.tsx) · [dates.ts](../../packages/maxitor-panel/src/pickers/dates.ts) · [pickers.css](../../packages/maxitor-panel/src/pickers/pickers.css) · `@maxitor/panel`

## Read and reuse markers

### [Change signs](http://localhost:3000/design-system#page-controls/status) · `panel.status`

Build every **Changes** filter with `changeFilterRows`. For example, `changeFilterRows(["added", "removed"])` keeps Added `+`, Changed `~`, Removed `−` and Unchanged `=` in order. Changed and Unchanged keep their signs while their labels fade. Switching a row off dims the whole row. Use `StatusDisk` or `StatusIcon` for the production SVG. Draft uses its own three state rows described in [Content](content.md).

Example states · `default`, `filters`, `empty`

Source · [StatusDisk.tsx](../../packages/maxitor-panel/src/compare/StatusDisk.tsx) · [StatusIcon.tsx](../../packages/maxitor-panel/src/compare/StatusIcon.tsx) · [status-disks.js](../../packages/maxitor-tokens/status-disks.js) · [index.ts](../../packages/maxitor-tokens/index.ts) · [shell.css](../../packages/maxitor-panel/src/shell/shell.css) · [compare.css](../../packages/maxitor-panel/src/compare/compare.css) · `@maxitor/panel`

### [People and initials](http://localhost:3000/design-system#page-controls/person) · `panel.person`

Use `PersonDisk` in a byline or person cell. Derive a stable color from the writer’s identity and keep it across views. Authors rows pass the initials to `StatusDisk`. Check Mina Park and Lee for two initials and one, then check the neutral fallback for a missing color.

Example states · `default`, `filters`, `empty`, `long`

Source · [PersonDisk.tsx](../../packages/maxitor-panel/src/content/PersonDisk.tsx) · [list.ts](../../packages/maxitor-panel/src/content/list.ts) · [people.ts](../../packages/maxitor-plugin-template/web/app/[org]/items/[item_id]/people.ts) · `@maxitor/panel`

### [Domains and kinds](http://localhost:3000/design-system#page-controls/domain) · `panel.domain`

Pass the drawing’s original SVG data URI in `FilterRow.iconSrc`. Keep its key, order and `absent` flag. Compare Publishing and Access with Billing, which has no matching note and uses a palette disk. The standalone map can also explain why another filter hides an enabled row.

Example states · `default`, `filters`, `empty`

Source · [types.ts](../../packages/maxitor-panel/src/shell/types.ts) · [Filters.tsx](../../packages/maxitor-panel/src/shell/Filters.tsx) · [tools.tsx](../../packages/gnomon-graph-viewer/src/panel/tools.tsx) · [graph_node_disk_icons.ts](../../packages/gnomon-graph-viewer/src/lib/icons/graph_node_disk_icons.ts) · [shell.css](../../packages/maxitor-panel/src/shell/shell.css) · `@maxitor/panel`

## Move around a page

### [Canvas](http://localhost:3000/design-system#page-controls/canvas) · `panel.canvas`

Give `MaxitorCanvas` a label and scene bounds inside `PanelPage`. Drag, scroll or use arrow keys with the canvas focused to pan. Pinch or use Ctrl or Command with the wheel to zoom around the pointer. The `+` and `−` keys zoom and `0` fits the scene. Keep editing and selection usable inside cards. Check that the dots follow the content and the surrounding toolbar stays put.

Example states · `default`

Source · [MaxitorCanvas.tsx](../../packages/maxitor-panel/src/canvas/MaxitorCanvas.tsx) · [camera.ts](../../packages/maxitor-panel/src/canvas/camera.ts) · [canvas.css](../../packages/maxitor-panel/src/canvas/canvas.css) · `@maxitor/panel`

### [Layers](http://localhost:3000/design-system#page-controls/layers) · `panel.layers`

Supply a `Layers` definition for mutually exclusive views of a page. Choose **Publishing**, then return to **All**. The default drops out of the address. A stale value gives way to the default through a single replacement. The upper rail can hide labels at 520 px or less when every option has an icon. Label groups can scroll.

Example states · `default`, `long`

Source · [Layers.tsx](../../packages/maxitor-panel/src/shell/Layers.tsx) · [types.ts](../../packages/maxitor-panel/src/shell/types.ts) · [shell.css](../../packages/maxitor-panel/src/shell/shell.css) · [address.ts](../../packages/maxitor-panel/src/shell/address.ts) · `@maxitor/panel`

### [Pills](http://localhost:3000/design-system#page-controls/pills) · `panel.pills`

Use the `Layers` radio group for a page choice. Move focus with Left and Right, which wrap, or jump with Home and End. Selection follows focus. Check **Billing** with a zero count and **All** without a count. The internal `Pills` component also supports a tab list.

Example states · `default`

Source · [Pills.tsx](../../packages/maxitor-panel/src/content/Pills.tsx) · [pills.css](../../packages/maxitor-panel/src/content/pills.css) · `@maxitor/panel`

### [Zoom and fit](http://localhost:3000/design-system#page-controls/zoom) · `panel.zoom`

Let the active canvas supply the first controls in the lower-left toolbar. Zoom in and out, check the percentage, then use **Fit**. A projected drawing exposes **Fit to window**. The fit accounts for the page controls. Switch regions and make sure zoom affects only the active scene.

Example states · `default`

Source · [BottomBar.tsx](../../packages/maxitor-panel/src/shell/BottomBar.tsx) · [ShellContext.tsx](../../packages/maxitor-panel/src/shell/ShellContext.tsx) · [MaxitorCanvas.tsx](../../packages/maxitor-panel/src/canvas/MaxitorCanvas.tsx) · [camera.ts](../../packages/maxitor-panel/src/canvas/camera.ts) · `@maxitor/panel`

### [Toolbar sections](http://localhost:3000/design-system#page-controls/sections) · `panel.sections`

After zoom, use a `choice` section for Cards or List, a `switch` for **Note details**, a `button` group for commands or a `drawing` section for the active drawing’s tools. Supply the number of drawing items. On a phone, more than three section items fold into **More** while the drawing tools stay mounted.

Example states · `default`

Source · [BottomBar.tsx](../../packages/maxitor-panel/src/shell/BottomBar.tsx) · [types.ts](../../packages/maxitor-panel/src/shell/types.ts) · [fold.ts](../../packages/maxitor-panel/src/shell/fold.ts) · [shell.css](../../packages/maxitor-panel/src/shell/shell.css) · `@maxitor/panel`

## Offer actions and handle results

### [Page actions](http://localhost:3000/design-system#page-controls/actions) · `panel.actions`

Offer **New note** at Now when the user can write. A past page can offer a named action on an exact milestone. A comparison gives the slot to change navigation. Compare **Read only** with **Comparison** and check the upper right on desktop and the area above the bottom toolbar on phones.

Example states · `default`, `dialog`, `compare`, `readonly`

Source · [Actions.tsx](../../packages/maxitor-panel/src/shell/Actions.tsx) · [types.ts](../../packages/maxitor-panel/src/shell/types.ts) · [address.ts](../../packages/maxitor-panel/src/shell/address.ts) · [shell.css](../../packages/maxitor-panel/src/shell/shell.css) · `@maxitor/panel`

### [Change navigation](http://localhost:3000/design-system#page-controls/stepper) · `panel.stepper`

Supply `ChangeStepper` with the ordered changes and a callback that locates the chosen item. No changes hide the control. Use the arrows or Shift with Up or Down to cycle. Open the count and choose a grouped row with Enter. Choosing a row or pressing Escape returns focus to the count. The list opens below on desktop and above on a phone.

Example states · `default`, `empty`, `long`

Source · [ChangeStepper.tsx](../../packages/maxitor-panel/src/compare/ChangeStepper.tsx) · [changes.ts](../../packages/maxitor-panel/src/compare/changes.ts) · [hooks.ts](../../packages/maxitor-panel/src/hooks.ts) · [compare.css](../../packages/maxitor-panel/src/compare/compare.css) · `@maxitor/panel`

### [Buttons](http://localhost:3000/design-system#page-controls/button) · `panel.button`

Use `Button` for a named action with a callback. The defaults are `secondary` and `type="button"`. Choose `primary`, `danger`, `link` or `icon` when the task calls for it. In the example, delete the local note and restore it. Check disabled actions and the keyboard focus indicator. Give an icon button an accessible name.

Example states · `default`

Source · [Button.tsx](../../packages/maxitor-panel/src/content/Button.tsx) · [button.css](../../packages/maxitor-panel/src/content/button.css) · `@maxitor/panel`

### [Shell icons](http://localhost:3000/design-system#page-controls/icon) · `panel.icon`

Choose the `Icon` name that matches the action, such as `cards`, `layout-lr` or `close-ports`. Put the accessible label on the parent control. Check names with `hasIcon`. An unknown name falls back to a dot and produces a development diagnostic. Reuse the production glyph in the mockup too.

Example states · `default`

Source · [icons.tsx](../../packages/maxitor-panel/src/shell/icons.tsx) · [shell.css](../../packages/maxitor-panel/src/shell/shell.css) · `@maxitor/panel`

### [Dialogs and sheets](http://localhost:3000/design-system#page-controls/dialog) · `panel.dialog`

Use `Dialog` with a title or accessible label. Its portal keeps the dialog in screen coordinates and isolates wheel and pointer input from the canvas. Escape or a press on the scrim requests dismissal. Try **New note** with an empty field and then with text. Scroll the long example on a phone with the keyboard open and reach **Cancel** and **Write**.

Example states · `default`, `dialog`, `long`

Source · [Dialog.tsx](../../packages/maxitor-panel/src/content/Dialog.tsx) · [panel.css](../../packages/maxitor-panel/src/panel.css) · `@maxitor/panel`

### [Empty, pending and refused results](http://localhost:3000/design-system#page-controls/empty) · `panel.empty`

Use `EmptyState` on the canvas to explain the current result. Distinguish a first visit with no notes from filters hiding all notes. Offer **Clear filters** in the latter case. Try **Retry** after an error and watch the pending message until the card returns. Keep protected content out of the denied state and editing out of the read-only state.

Example states · `default`, `empty`, `readonly`, `loading`, `error`, `denied`

Source · [EmptyState.tsx](../../packages/maxitor-panel/src/content/EmptyState.tsx) · [shell.css](../../packages/maxitor-panel/src/shell/shell.css) · `@maxitor/panel`

## Work with diagrams

Choose the host first. In a panel, the page supplies Filters and the toolbar around the drawing. In the standalone viewer, the viewer owns navigation, history and room controls. The `viewer-map` state selects the standalone example. The family states open the corresponding panel. `compare` opens the sample comparison. Some controls depend on the chosen domain, model or revision. See [the diagram hosts](placement.md) and [the five families](content.md).

### [Drawing filters](http://localhost:3000/design-system#page-controls/diagram.filters) · `diagram.filters`

Use the row symbols as the legend. Expand a section to change its choices. Keep all four signs when a Changes section is present. The viewer folds to **Show filter** on a phone and normally hides filters in side B except in Events. The panel projects rows into its own `Filters` through `FilterSlot`.

Example states · `map`, `erd`, `use-cases`, `lifecycles`, `events`, `viewer-map`, `compare`

Source · [ErdFilterPanel.tsx](../../packages/gnomon-graph-viewer/src/components/ui/ErdFilterPanel/ErdFilterPanel.tsx) · [tools.tsx](../../packages/gnomon-graph-viewer/src/panel/tools.tsx) · [erdFilterPresence.ts](../../packages/gnomon-graph-viewer/src/lib/erdFilterPresence.ts) · `gnomon-graph-viewer`

### [Drawing colors](http://localhost:3000/design-system#page-controls/diagram.paint) · `diagram.paint`

The viewer’s `GearShift` appears below filters with at least two eligible paint sources. Switch from **Domains** to **Node types** on the map. Selecting a source opens that section. Opening a section by its title preserves the current colors.

Example states · `viewer-map`, `compare`

Source · [ErdFilterPanel.tsx](../../packages/gnomon-graph-viewer/src/components/ui/ErdFilterPanel/ErdFilterPanel.tsx) · `gnomon-graph-viewer`

### [Hidden items](http://localhost:3000/design-system#page-controls/diagram.hidden-mark) · `diagram.hidden-mark`

In **Standalone viewer**, open **Show filter** on a phone, then turn off **Entity**. **EntityField** remains checked. Press Enter on **What hides EntityField** to see the blocking choice, then use **Show Entity**. Several blockers offer **Show all** with a count. Switch to **Map** to compare the ordinary panel rows.

Example states · `viewer-map`, `map`

Source · [HiddenMark.tsx](../../packages/gnomon-graph-viewer/src/components/ui/ErdFilterPanel/HiddenMark.tsx) · [mapFilterRows.ts](../../packages/gnomon-graph-viewer/src/lib/mapFilterRows.ts) · `gnomon-graph-viewer`

### [Viewer zoom](http://localhost:3000/design-system#page-controls/diagram.zoom) · `diagram.zoom`

Use `ZoomToolbar` in the viewer’s lower left before the family tools. Read the percentage after each zoom step and use **Fit to window** to recover the whole drawing. Check the larger phone buttons. In a panel, let `BottomBar` operate the projected camera.

Example states · `viewer-map`, `compare`

Source · [ZoomToolbar.tsx](../../packages/gnomon-graph-viewer/src/components/ui/ZoomToolbar/ZoomToolbar.tsx) · `gnomon-graph-viewer`

### [Cards on hover](http://localhost:3000/design-system#page-controls/diagram.hover-cards) · `diagram.hover-cards`

Use the family’s switch to show or hide personal element cards on the map, ERD or Events. The active panel publishes its tools into the page toolbar. A read-only panel suppresses personal hover cards. Keep this setting separate from selection and from another participant’s preview.

Example states · `map`, `erd`, `events`, `viewer-map`, `compare`

Source · [ToolbarIcons.tsx](../../packages/gnomon-graph-viewer/src/components/ui/ZoomToolbar/ToolbarIcons.tsx) · [hoverCardsOn.ts](../../packages/gnomon-graph-viewer/src/lib/hoverCardsOn.ts) · [DiagramPanel.tsx](../../packages/gnomon-graph-viewer/src/panel/DiagramPanel.tsx) · `gnomon-graph-viewer`

### [Layout presets](http://localhost:3000/design-system#page-controls/diagram.layouts) · `diagram.layouts`

Use the production layout buttons after zoom. Try Dot from left to right and top to bottom. ERD also supports Neato, FDP and Circo. Turn **Boundary** off in Use cases to try Neato or FDP. Lifecycles and Events use the two Dot directions.

Example states · `erd`, `use-cases`, `lifecycles`, `events`, `viewer-map`, `compare`

Source · [layoutEngineGlyphs.tsx](../../packages/gnomon-graph-viewer/src/erd/parts/ErdGraphvizCanvas/layoutEngineGlyphs.tsx) · [ErdGraphvizCanvas.tsx](../../packages/gnomon-graph-viewer/src/erd/parts/ErdGraphvizCanvas/ErdGraphvizCanvas.tsx) · [UseCaseDiagramViewer.tsx](../../packages/gnomon-graph-viewer/src/use-cases/UseCaseDiagramViewer.tsx) · [LifecycleFsmViewer.tsx](../../packages/gnomon-graph-viewer/src/lifecycle/LifecycleFsmViewer.tsx) · [EventsExplorer.tsx](../../packages/gnomon-graph-viewer/src/events/EventsExplorer.tsx) · `gnomon-graph-viewer`

### [Boundary and 1-hop](http://localhost:3000/design-system#page-controls/diagram.boundary) · `diagram.boundary`

Use **Boundary** for domains in Logical ERD and in Use cases. A page scoped to a single domain can also offer **1-hop** to include neighbors. In ERD this choice can apply in either model. Check the available controls after changing scope.

Example states · `erd`, `use-cases`, `viewer-map`, `compare`

Source · [OneHopToggle.tsx](../../packages/gnomon-graph-viewer/src/components/ui/OneHopToggle/OneHopToggle.tsx) · `gnomon-graph-viewer`

### [Fold all boundaries](http://localhost:3000/design-system#page-controls/diagram.fold-frames) · `diagram.fold-frames`

Use **Collapse all boundaries** for a drawing with expanded or mixed frames. Once all are folded, the same control expands them. ERD frames can represent domains or resources. Use cases offers the control while **Boundary** is on.

Example states · `erd`, `use-cases`, `viewer-map`, `compare`

Source · [ToolbarIcons.tsx](../../packages/gnomon-graph-viewer/src/components/ui/ZoomToolbar/ToolbarIcons.tsx) · `gnomon-graph-viewer`

## Use the controls for one family

### [Open the ERD](http://localhost:3000/design-system#page-controls/diagram.map-fallback) · `diagram.map-fallback`

If the map cannot use WebGL, show the map’s alert. Supply `onOpenErd` to offer **Open the ERD** when the host can take the reader there. Check the alert alone in hosts without that callback.

Example states · `map`, `viewer-map`, `compare`

Source · [MapViewer.tsx](../../packages/gnomon-graph-viewer/src/map/MapViewer.tsx) · `gnomon-graph-viewer`

### [Logical and Physical ERD](http://localhost:3000/design-system#page-controls/diagram.model) · `diagram.model`

Use the top-center `ErdModelPill` to switch from logical entities to physical copies grouped by resource. Compare the domain or resource counts. When storage information is missing or no resource stores the tables, read the reason on **Physical**. A split view omits the duplicate model control in B.

Example states · `erd`, `viewer-map`, `compare`

Source · [ErdModelPill.tsx](../../packages/gnomon-graph-viewer/src/erd/parts/ErdGraphvizCanvas/ErdModelPill.tsx) · `gnomon-graph-viewer`

### [Fold all tables](http://localhost:3000/design-system#page-controls/diagram.fold-tables) · `diagram.fold-tables`

Offer this command when table rows can be hidden. Collapse one table, then use **Collapse all tables** and **Expand all tables** to clear individual exceptions. Logical and Physical keep separate field settings.

Example states · `erd`, `viewer-map`, `compare`

Source · [ToolbarIcons.tsx](../../packages/gnomon-graph-viewer/src/components/ui/ZoomToolbar/ToolbarIcons.tsx) · `gnomon-graph-viewer`

### [Copy an ERD name](http://localhost:3000/design-system#page-controls/diagram.copy-name) · `diagram.copy-name`

Click a table, field or resource name to copy its bare text, including in Diff where the sign is separate. Drag to move the drawing without copying. On touch, open the card and use its copy button. If clipboard access fails, use the selection offered for manual copying.

Example states · `erd`, `viewer-map`, `compare`

Source · [erdCopy.ts](../../packages/gnomon-graph-viewer/src/lib/erdCopy.ts) · [ElementCard.tsx](../../packages/gnomon-graph-viewer/src/shared/ElementCard/ElementCard.tsx) · `gnomon-graph-viewer`

### [Fold a use-case domain](http://localhost:3000/design-system#page-controls/diagram.domain-fold) · `diagram.domain-fold`

With **Boundary** on, click a domain title or its folded box to hide or restore the actions in that domain. Enter and Space work on the focused control. Turning Boundary off removes the domain control.

Example states · `use-cases`, `viewer-map`, `compare`

Source · [UseCaseDiagramViewer.tsx](../../packages/gnomon-graph-viewer/src/use-cases/UseCaseDiagramViewer.tsx) · `gnomon-graph-viewer`

### [Start from](http://localhost:3000/design-system#page-controls/diagram.start) · `diagram.start`

Choose **Domains**, **Events** or **Actions** to establish the first layer of the Events drawing. Check the counts before choosing. A change of starting layer closes the open ports and fits the new roots.

Example states · `events`, `viewer-map`, `compare`

Source · [ModePill.tsx](../../packages/gnomon-graph-viewer/src/events/ModePill.tsx) · [eventsExplorer.ts](../../packages/gnomon-graph-viewer/src/lib/eventsExplorer.ts) · `gnomon-graph-viewer`

### [Open an Events port](http://localhost:3000/design-system#page-controls/diagram.ports) · `diagram.ports`

Use the port beside a node in horizontal layout or below it in vertical layout. Open an event’s emitters or domains. If related nodes are already visible, the port can join or unjoin them. Check the closed-port change counts in Diff.

Example states · `events`, `viewer-map`, `compare`

Source · [ExplorerNode.tsx](../../packages/gnomon-graph-viewer/src/events/ExplorerNode.tsx) · [EventsExplorer.tsx](../../packages/gnomon-graph-viewer/src/events/EventsExplorer.tsx) · [eventsExplorer.ts](../../packages/gnomon-graph-viewer/src/lib/eventsExplorer.ts) · `gnomon-graph-viewer`

### [Close every port](http://localhost:3000/design-system#page-controls/diagram.close-ports) · `diagram.close-ports`

Use this toolbar action to return to the first layer and refit it in one step. The button is disabled with no open ports. Try opening a domain’s events, then closing every port.

Example states · `events`, `viewer-map`, `compare`

Source · [EventsExplorer.tsx](../../packages/gnomon-graph-viewer/src/events/EventsExplorer.tsx) · `gnomon-graph-viewer`

### [Follow an event link](http://localhost:3000/design-system#page-controls/diagram.event-links) · `diagram.event-links`

Open an event card and follow **Emitted by** to the domain’s use cases. A **Domains** link opens that domain’s Events. Follow the links supplied by the card and omit unavailable destinations.

Example states · `events`, `viewer-map`, `compare`

Source · [ElementCard.tsx](../../packages/gnomon-graph-viewer/src/shared/ElementCard/ElementCard.tsx) · [EventsExplorer.tsx](../../packages/gnomon-graph-viewer/src/events/EventsExplorer.tsx) · `gnomon-graph-viewer`

## Operate the standalone viewer

These examples use local snapshots and a simulated room. The `viewer-map` state identifies the viewer host. A room demonstration can start on an ERD and a service example can start with the address field. Use the viewer sidebar to select a drawing.

### [Navigation](http://localhost:3000/design-system#page-controls/diagram.navigation) · `diagram.navigation`

Use `LeftSidebar` to open a diagram or select a lifecycle entity. Expand and collapse a domain, inspect a long label and try reloading. In a comparison, check entries present on one side and the result of **Changed only** when nothing changed.

Example states · `viewer-map`, `compare`

Source · [LeftSidebar.tsx](../../packages/maxitor/maxitor-web/client/src/components/navigation/LeftSidebar/LeftSidebar.tsx) · [SidebarRowIcon.tsx](../../packages/maxitor/maxitor-web/client/src/components/navigation/LeftSidebar/SidebarRowIcon.tsx) · [SidebarToggleIcon.tsx](../../packages/maxitor/maxitor-web/client/src/components/navigation/LeftSidebar/SidebarToggleIcon.tsx) · [SwitchServiceIcon.tsx](../../packages/maxitor/maxitor-web/client/src/components/navigation/LeftSidebar/SwitchServiceIcon.tsx) · [ReloadServiceButton.tsx](../../packages/maxitor/maxitor-web/client/src/components/navigation/LeftSidebar/ReloadServiceButton.tsx) · `maxitor-client`

### [Service or history address](http://localhost:3000/design-system#page-controls/diagram.service) · `diagram.service`

Use `ServiceUrlInput` before a graph is open. Enter an address and press Enter or **Load graph**. Inspect the masked read key and choose, copy or remove a recent address in the production viewer. Use only a sample address in the catalog.

Example states · `viewer-map`, `compare`

Source · [ServiceUrlInput.tsx](../../packages/maxitor/maxitor-web/client/src/components/navigation/LeftSidebar/ServiceUrlInput.tsx) · `maxitor-client`

### [Project footer](http://localhost:3000/design-system#page-controls/diagram.footer) · `diagram.footer`

Keep the project identity and version at the foot of the viewer drawer. Collapse the drawer to check the icon and tooltip. The sample prevents navigation away from the example.

Example states · `viewer-map`, `compare`

Source · [ProjectFooter.tsx](../../packages/maxitor/maxitor-web/client/src/components/navigation/LeftSidebar/ProjectFooter.tsx) · `maxitor-client`

### [Version selection](http://localhost:3000/design-system#page-controls/diagram.version) · `diagram.version`

Use the viewer’s `VersionButton` when history has a selectable point. Inspect the current name or the A and B pair and change counts. Use Shift with Left or Right to step through individual versions. Check the unavailable arrow at either end and the compact names on a phone.

Example states · `viewer-map`, `compare`

Source · [VersionButton.tsx](../../packages/maxitor/maxitor-web/client/src/components/history/VersionButton/VersionButton.tsx) · `maxitor-client`

### [Version picker](http://localhost:3000/design-system#page-controls/diagram.picker) · `diagram.picker`

Choose **One**, **Diff** or **Side by side** and inspect the selected messages. When available, toggle versions with no graph changes. Selection keeps the picker open. Escape or an outside press closes it. On a phone, read the stacked messages in the bottom sheet.

Example states · `viewer-map`, `compare`

Source · [VersionPicker.tsx](../../packages/maxitor/maxitor-web/client/src/components/history/VersionPicker/VersionPicker.tsx) · `maxitor-client`

### [Version track](http://localhost:3000/design-system#page-controls/diagram.track) · `diagram.track`

Click a point or drag a handle on the track. Older versions sit to the left. With a handle focused, use Left and Right for one step, Home and End for the ends, or Shift with Left and Right to move the pair. Crossing the handles exchanges their sides.

Example states · `viewer-map`, `compare`

Source · [VersionTrack.tsx](../../packages/maxitor/maxitor-web/client/src/components/history/VersionTrack/VersionTrack.tsx) · `maxitor-client`

### [Viewer change navigation](http://localhost:3000/design-system#page-controls/diagram.stepper) · `diagram.stepper`

In a comparison, use Shift with Up or Down or select a row from the grouped list. The chosen change updates the position. The viewer places the stepper beside the version control on desktop and at the lower right on phones. It disappears when there are no steps.

Example states · `viewer-map`, `compare`

Source · [ChangeStepper.tsx](../../packages/maxitor/maxitor-web/client/src/components/diagrams/MapViewer/ChangeStepper.tsx) · [VersionButton.tsx](../../packages/maxitor/maxitor-web/client/src/components/history/VersionButton/VersionButton.tsx) · `maxitor-client`

### [Room controls](http://localhost:3000/design-system#page-controls/diagram.room) · `diagram.room`

Choose **Open room** at the right of the top row. Use the invitation, pointer visibility and leave controls after joining. In compact mode open **Room** to reach those actions. The example uses local participants and opens no network session.

Example states · `viewer-map`, `compare`

Source · [RoomBar.tsx](../../packages/maxitor/maxitor-web/client/src/rooms/RoomBar/RoomBar.tsx) · `maxitor-client`

### [Participants](http://localhost:3000/design-system#page-controls/diagram.circles) · `diagram.circles`

Select a participant to open their card. Check the participant on another page, the follow indicator and follower counts. Narrow the window and open the additional people grouped under **+N**.

Example states · `viewer-map`, `compare`

Source · [Circles.tsx](../../packages/maxitor/maxitor-web/client/src/rooms/Circles/Circles.tsx) · [Avatar.tsx](../../packages/maxitor/maxitor-web/client/src/rooms/Circles/Avatar.tsx) · `maxitor-client`

### [Room name](http://localhost:3000/design-system#page-controls/diagram.room-name) · `diagram.room-name`

Use `NameDialog` when opening, joining or renaming in a room. Edit the display name and confirm to update the sample participant. Cancel to leave the prior name in place. Keep any validation error with the field.

Example states · `viewer-map`, `compare`

Source · [NameDialog.tsx](../../packages/maxitor/maxitor-web/client/src/rooms/NameDialog/NameDialog.tsx) · `maxitor-client`

### [Leave before changing services](http://localhost:3000/design-system#page-controls/diagram.room-leave) · `diagram.room-leave`

When a service change would leave a room, show `LeaveForServiceDialog`. Cancel to keep the current room and drawing. Confirm to leave and return to service selection. Try both paths with **Reset** between them.

Example states · `viewer-map`, `compare`

Source · [LeaveForServiceDialog.tsx](../../packages/maxitor/maxitor-web/client/src/rooms/RoomBar/LeaveForServiceDialog.tsx) · `maxitor-client`

The [placement checks](../../packages/maxitor/maxitor-core/web/scripts/design-system-placement.mjs) exercise keyboard focus, nested phone sheets and conflicting styles. The [drawing checks](../../packages/maxitor/maxitor-core/web/scripts/design-system-diagrams.mjs) cover the five families and the viewer’s hidden-row explanation.
