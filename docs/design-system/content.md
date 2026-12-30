# Content

[Design system](README.md) · [Open Content in the catalog](http://localhost:3000/design-system#content) · [Review](review.md)

Use a card for one item, a compact table for a short set of values, and a `DataTable` when the reader must move through many records. Keep headings, notices, cards, rows and empty results on the page’s canvas. [Page controls](page-controls.md) explains how to filter or change the view. [Placement](placement.md) shows where the camera, toolbar and overlays belong.

Each heading opens the production example with sample data. The IDs under **Example states** identify the available starting points. Use **Example state** when the example offers several. Try **Expand** for a full window and **Reset** to repeat the interaction.

## Read a collection

### [Cards](http://localhost:3000/design-system#content/card) · `panel.card`

Give `Card` an optional `head` with a heading, writer, metadata or tools. Group related cards in `mx-cards`. Compare the long writer name and unbroken text at desktop and phone widths. Try the read-only example, then use the comparison to inspect the marks on individual cards.

Example states · `default`, `empty`, `compare`, `long`, `readonly`

Source · [Card.tsx](../../packages/maxitor-panel/src/content/Card.tsx) · [panel.css](../../packages/maxitor-panel/src/panel.css) · `@maxitor/panel`

### [Lists on the canvas](http://localhost:3000/design-system#content/list) · `panel.list`

Supply `DataTable` with a row key, an anchor per record and columns. Author, Note, Written and Minutes illustrate person, text, date and numeric cells. Pan the long list until the original rows leave the viewport. The heading stays in view, only nearby rows render, and every row retains an addressable position. Filter the list to check the visible and total counts.

Example states · `default`, `empty`, `compare`, `long`

Source · [DataTable.tsx](../../packages/maxitor-panel/src/content/DataTable.tsx) · [list.ts](../../packages/maxitor-panel/src/content/list.ts) · [panel.css](../../packages/maxitor-panel/src/panel.css) · `@maxitor/panel`

### [Compact tables](http://localhost:3000/design-system#content/table) · `panel.table`

Use the public `mx-table` styles for a short table with headers and wrapped cells. Try the long example on a phone and read the last row. An empty table can give way to an explanation in the same scene. Move to `DataTable` when the list needs virtualized rows.

Example states · `default`, `empty`, `long`

Source · [panel.css](../../packages/maxitor-panel/src/panel.css) · `@maxitor/panel`

### [Details attached to an item](http://localhost:3000/design-system#content/anchored-card) · `panel.anchored-card`

Give the item a stable `data-room-anchor` and supply `readCard` to `PanelPage`. Hover a card, reach a focusable card with Tab or tap it on a phone. Keep details near the visible item and clear them when the anchor disappears. A pinned detail can coexist with a leader preview. Offset them when they share an anchor.

Example states · `default`

Source · [AnchoredCards.tsx](../../packages/maxitor-panel/src/content/AnchoredCards.tsx) · [panel.css](../../packages/maxitor-panel/src/panel.css) · [place.ts](../../packages/maxitor-panel/src/compare/place.ts) · `@maxitor/panel`

## Explain a change

Use the [shared change signs](http://localhost:3000/design-system#page-controls/status) alongside the text. Keep the removed value readable so a reviewer can tell what was lost. When a filter hides everything, explain how to recover the rows.

### [Change marks](http://localhost:3000/design-system#content/marks) · `panel.marks`

Set `data-change` on the item or row. Added, changed and removed items get the corresponding border or row treatment. With `data-paint="changes"`, unchanged content fades. Hover it or mark it with `data-marked` to restore full opacity. Switch the paint source and compare the result.

Example states · `default`

Source · [marks.css](../../packages/maxitor-panel/src/compare/marks.css) · `@maxitor/panel`

### [Difference cards](http://localhost:3000/design-system#content/diff) · `panel.diff`

Use `DiffCard` for a selected change. Put it beside the anchor and supply a fallback point. Show each property path with its values as text. A replacement strikes the previous value. Group child changes when only parts differ. Step to another change, then dismiss the card with Escape or a press outside.

Example states · `default`

Source · [DiffCard.tsx](../../packages/maxitor-panel/src/compare/DiffCard.tsx) · [compare.css](../../packages/maxitor-panel/src/compare/compare.css) · `@maxitor/panel`

### [Intermediate revisions](http://localhost:3000/design-system#content/versions) · `panel.versions`

Put `VersionsBetween` in the comparison details and pass the intermediate versions in chronological order. Expand the count to see the newest first. Open **Review process** to read the full text and try **Revised handbook** with only a title. Adjacent revisions have no intermediate count.

Example states · `default`, `empty`, `long`

Source · [VersionsBetween.tsx](../../packages/maxitor-panel/src/compare/VersionsBetween.tsx) · [compare.css](../../packages/maxitor-panel/src/compare/compare.css) · `@maxitor/panel`

## Work with Notes

A Draft compares one writer’s pending work with its base. Published shows a revision in force at the selected moment. Check the same item before editing, during a local edit and after cancellation. Try the phone action sheet as well as the desktop tools.

### [Draft and publication headings](http://localhost:3000/design-system#content/note-heading) · `panel.note-heading`

Place `RevisionCard` or `DraftHead` above the Notes collection. Inspect the publication title, revision and pending count, then open the draft. Build the **State** rows with `stateRows` so New, Changed and Deleted retain their signs even at zero. Published comparisons use all four **Changes** rows. Check the title when no publication exists.

Example states · `default`, `empty`, `long`, `readonly`

Source · [DraftView.tsx](../../packages/maxitor-plugin-template/web/app/[org]/items/[item_id]/DraftView.tsx) · [revision.tsx](../../packages/maxitor-plugin-template/web/app/[org]/notes/revision.tsx) · [marking.tsx](../../packages/maxitor-plugin-template/web/app/[org]/notes/marking.tsx) · [draft.ts](../../packages/maxitor-plugin-template/web/app/[org]/notes/draft.ts) · [notes.css](../../packages/maxitor-plugin-template/web/app/notes.css) · `maxitor-notes-web`

### [Editing and reverting](http://localhost:3000/design-system#content/note-tools) · `panel.note-tools`

Place tools after the writer in the header. In Draft, **Edit** opens the inline editor and **Revert** removes a pending change. In Published, Edit and Delete prepare personal draft changes. On a phone, open **More** for the available actions. Clear the editor to see Save disabled, cancel and check the original text. Hide editing on read-only views.

Example states · `default`, `dialog`, `readonly`

Source · [DraftView.tsx](../../packages/maxitor-plugin-template/web/app/[org]/items/[item_id]/DraftView.tsx) · [PublishedView.tsx](../../packages/maxitor-plugin-template/web/app/[org]/items/[item_id]/published/PublishedView.tsx) · [parts.tsx](../../packages/maxitor-plugin-template/web/app/[org]/notes/parts.tsx) · [notes.css](../../packages/maxitor-plugin-template/web/app/notes.css) · `maxitor-notes-web`

### [Inserted and deleted text](http://localhost:3000/design-system#content/note-marking) · `panel.note-marking`

Pass the earlier and current text to `Marking`. Use **Show original** and **Show changes** to check word order and line breaks. An edit distinguishes inserted words from struck words. A deleted note retains its whole body with a strike through it. Keep the same reading order in a revert preview.

Example states · `default`, `long`

Source · [marking.tsx](../../packages/maxitor-plugin-template/web/app/[org]/notes/marking.tsx) · [notes.css](../../packages/maxitor-plugin-template/web/app/notes.css) · `maxitor-notes-web`

### [Conflicts and refusals](http://localhost:3000/design-system#content/note-warning) · `panel.note-warning`

Open **Review changes** when the published note has changed. Compare the published text with the personal draft. Choose **Overwrite with mine** or **Give up mine** to enable **Done**. A refused publication or rollback keeps its explanation and permitted link details in the active dialog. Include a way back when there are no visible links.

Example states · `default`, `dialog`

Source · [marking.tsx](../../packages/maxitor-plugin-template/web/app/[org]/notes/marking.tsx) · [draft.ts](../../packages/maxitor-plugin-template/web/app/[org]/notes/draft.ts) · [RevisionDialog.tsx](../../packages/maxitor-plugin-template/web/app/[org]/notes/RevisionDialog.tsx) · [notes.css](../../packages/maxitor-plugin-template/web/app/notes.css) · `maxitor-notes-web`

## Show a shared view

Use the catalog’s synthetic participants and previews. Keep private targets out of shared state. Try the controls in a second view to check that a preview leaves the reader’s own selections and edits intact.

### [Form preview](http://localhost:3000/design-system#content/form-preview) · `panel.form-preview`

Choose **Preview note**. `FormMirror` presents the permitted fields, scroll position and nested windows as a passive copy. Check that the text is readable and the actions are inert. Escape or an outside press dismisses the sample preview without submitting anything.

Example states · `default`, `dialog`

Source · [FormMirror.tsx](../../packages/maxitor-panel/src/windows/FormMirror.tsx) · [WindowLayer.tsx](../../packages/maxitor-panel/src/windows/WindowLayer.tsx) · [editorPaint.ts](../../packages/maxitor-panel/src/windows/editorPaint.ts) · `@maxitor/panel`

### [Panel pointers](http://localhost:3000/design-system#content/pointers) · `panel.pointers`

Choose **On note** to attach the sample pointer to the visible card. Try **Off screen** for an edge indicator and **Hide** to remove it. Route coordinates through the active canvas or visible viewport. A remote click can show a ripple without activating the underlying control.

Example states · `default`

Source · [GroupPointers.ts](../../packages/maxitor-panel/src/canvas/GroupPointers.ts) · [anchors.ts](../../packages/maxitor-panel/src/canvas/anchors.ts) · [canvas.css](../../packages/maxitor-panel/src/canvas/canvas.css) · `@maxitor/panel`

### [Selection and legend preview](http://localhost:3000/design-system#content/focus-preview) · `panel.focus-preview`

Use **Next note**, **Clear selection** and **Show legend** to try public selection and legend changes. `reflectPanelFocus` outlines the matching anchor and reflects legend visibility. Clear the outline when its target disappears and skip private targets.

Example states · `default`

Source · [panelFocus.ts](../../packages/maxitor-panel/src/canvas/panelFocus.ts) · `@maxitor/panel`

## Read the five diagram families

A family state opens the panel example. The `viewer-map` state selects the standalone renderer where available. `compare` opens the captured revisions. Use [the family controls](page-controls.md) for layouts, coloring, filters and folded elements.

### [Map](http://localhost:3000/design-system#content/diagram.map) · `diagram.map`

Start with domain areas and link bundles. Zoom in until individual nodes appear. Hover or tap for details, select an item and clear it on empty space. Try filtering a node type and then restoring it. The map keeps the positions. In comparison, turning off **Added** also changes the number of steps.

Example states · `map`, `viewer-map`, `compare`

Source · [MapViewer.tsx](../../packages/gnomon-graph-viewer/src/map/MapViewer.tsx) · [mapEngine.ts](../../packages/gnomon-graph-viewer/src/map/mapEngine.ts) · [mapFilterRows.ts](../../packages/gnomon-graph-viewer/src/lib/mapFilterRows.ts) · `gnomon-graph-viewer`

### [Map areas and bundles](http://localhost:3000/design-system#content/diagram.map-area) · `diagram.map-area`

Click a folded area to move into it, or use its change count to reach the first change. Hover a bundle to inspect the grouped links and counts. Keep badges attached to their own domain while the camera moves.

Example states · `map`, `viewer-map`, `compare`

Source · [mapEngine.ts](../../packages/gnomon-graph-viewer/src/map/mapEngine.ts) · `gnomon-graph-viewer`

### [Entity relationships](http://localhost:3000/design-system#content/diagram.erd) · `diagram.erd`

Inspect the diagram for one domain or all domains. Compare **Logical** entities with **Physical** copies by resource. Use Domains, Kinds when available, and Resources in Physical. Distinguish an empty model, a filtered result and a layout error. The layout worker has an on-page fallback.

Example states · `erd`, `viewer-map`, `compare`

Source · [ErdViewer.tsx](../../packages/gnomon-graph-viewer/src/erd/ErdViewer.tsx) · [ErdGraphvizCanvas.tsx](../../packages/gnomon-graph-viewer/src/erd/parts/ErdGraphvizCanvas/ErdGraphvizCanvas.tsx) · [erdLayoutClient.ts](../../packages/gnomon-graph-viewer/src/lib/erdLayoutClient.ts) · [erdLayout.worker.ts](../../packages/gnomon-graph-viewer/src/erd/erdLayout.worker.ts) · [erdLayout.ts](../../packages/gnomon-graph-viewer/src/lib/erdLayout.ts) · `gnomon-graph-viewer`

### [ERD tables](http://localhost:3000/design-system#content/diagram.table) · `diagram.table`

Read the kind in the header and expand the field rows. Fold the table to retain keys and connected fields. In Diff, changed rows also remain visible. Inspect a field shared by physical copies and check that its selection survives the fold.

Example states · `erd`, `viewer-map`, `compare`

Source · [ErdGraphvizCanvas.tsx](../../packages/gnomon-graph-viewer/src/erd/parts/ErdGraphvizCanvas/ErdGraphvizCanvas.tsx) · [buildDotSource.ts](../../packages/gnomon-graph-viewer/src/lib/buildDotSource.ts) · [erdCollapse.ts](../../packages/gnomon-graph-viewer/src/lib/erdCollapse.ts) · `gnomon-graph-viewer`

### [Relationships](http://localhost:3000/design-system#content/diagram.relationship) · `diagram.relationship`

Follow a relationship line to highlight its tables. Read both endpoint labels and inspect the relationship card for multiplicities. In a folded view, check whether a line represents a bundle before interpreting the endpoints.

Example states · `erd`, `viewer-map`, `compare`

Source · [erdPostPass.ts](../../packages/gnomon-graph-viewer/src/lib/erdPostPass.ts) · [erdCard.ts](../../packages/gnomon-graph-viewer/src/lib/erdCard.ts) · `gnomon-graph-viewer`

### [Domain and resource frames](http://localhost:3000/design-system#content/diagram.contour) · `diagram.contour`

Click the empty area of a frame to fold it, or the folded box to reopen it. Click a bundle to open the boxes at its ends. Use this gesture for logical domains and for resource frames in Physical.

Example states · `erd`, `viewer-map`, `compare`

Source · [erdPostPass.ts](../../packages/gnomon-graph-viewer/src/lib/erdPostPass.ts) · [ErdGraphvizCanvas.tsx](../../packages/gnomon-graph-viewer/src/erd/parts/ErdGraphvizCanvas/ErdGraphvizCanvas.tsx) · `gnomon-graph-viewer`

### [Use cases](http://localhost:3000/design-system#content/diagram.use-cases) · `diagram.use-cases`

Trace a role to an action and inspect their link. Use **Elements** to filter Actions or Roles and **Domains** for the owning domain. In a comparison, select a signed label and read the grouped action parts. Removed elements use the removal marks and dashed lines.

Example states · `use-cases`, `viewer-map`, `compare`

Source · [UseCaseDiagramViewer.tsx](../../packages/gnomon-graph-viewer/src/use-cases/UseCaseDiagramViewer.tsx) · [useCaseDiff.ts](../../packages/gnomon-graph-viewer/src/lib/useCaseDiff.ts) · [buildDomainUseCaseDotSource.ts](../../packages/gnomon-graph-viewer/src/lib/buildDomainUseCaseDotSource.ts) · `gnomon-graph-viewer`

### [Lifecycles](http://localhost:3000/design-system#content/diagram.lifecycles) · `diagram.lifecycles`

Choose the entity in the host, then trace initial, intermediate and final states. Use **Elements** when multiple state types are present. Switch the Dot direction and inspect a state or transition. The two captured lifecycle definitions agree, so the comparison has no change stepper.

Example states · `lifecycles`, `viewer-map`, `compare`

Source · [LifecycleFsmViewer.tsx](../../packages/gnomon-graph-viewer/src/lifecycle/LifecycleFsmViewer.tsx) · [lifecycleDiff.ts](../../packages/gnomon-graph-viewer/src/lib/lifecycleDiff.ts) · [buildLifecycleFsmDotSource.ts](../../packages/gnomon-graph-viewer/src/lib/buildLifecycleFsmDotSource.ts) · `gnomon-graph-viewer`

### [Events](http://localhost:3000/design-system#content/diagram.events) · `diagram.events`

Choose **Domains**, **Events** or **Actions** as the first layer. Open ports to trace vocabulary membership and emissions. The available sections follow the layers. For example, a domain can expose Coverage, and an emitting action can expose Methods. Try closing every port, then switch the starting layer.

Example states · `events`, `viewer-map`, `compare`

Source · [EventsExplorer.tsx](../../packages/gnomon-graph-viewer/src/events/EventsExplorer.tsx) · [eventsExplorer.ts](../../packages/gnomon-graph-viewer/src/lib/eventsExplorer.ts) · `gnomon-graph-viewer`

### [Event explorer nodes](http://localhost:3000/design-system#content/diagram.event-node) · `diagram.event-node`

Inspect a domain’s vocabulary, an event’s fields and emitters, or an action’s method bands. Hover a node to dim unrelated items. Press its body to toggle the main available port. Use the individual ports to follow a different relation.

Example states · `events`, `viewer-map`, `compare`

Source · [ExplorerNode.tsx](../../packages/gnomon-graph-viewer/src/events/ExplorerNode.tsx) · [eventsExplorer.ts](../../packages/gnomon-graph-viewer/src/lib/eventsExplorer.ts) · [EventsExplorer.tsx](../../packages/gnomon-graph-viewer/src/events/EventsExplorer.tsx) · [explorerLook.ts](../../packages/gnomon-graph-viewer/src/events/explorerLook.ts) · `gnomon-graph-viewer`

## Inspect a drawing

### [Loading and errors](http://localhost:3000/design-system#content/diagram.shell) · `diagram.shell`

Keep the surrounding frame available when `DiagramShell` shows progress or an error. Verify that the centered indicator gives way to the drawing and that a family error stays with its own region.

Example states · `map`, `erd`, `use-cases`, `lifecycles`, `events`, `viewer-map`, `compare`

Source · [DiagramShell.tsx](../../packages/gnomon-graph-viewer/src/shared/DiagramShell/DiagramShell.tsx) · `gnomon-graph-viewer`

### [Messages for one side](http://localhost:3000/design-system#content/diagram.half-note) · `diagram.half-note`

When locating a counterpart across a comparison, place `HalfNote` at the top center of the affected drawing. Distinguish **Brought to the centre**, **Hidden by the filters** and **Not in this version**. A filtered item can be recovered by changing the filters.

Example states · `map`, `erd`, `use-cases`, `lifecycles`, `events`, `viewer-map`, `compare`

Source · [HalfNote.tsx](../../packages/gnomon-graph-viewer/src/shared/HalfNote.tsx) · [halfPicking.ts](../../packages/gnomon-graph-viewer/src/lib/halfPicking.ts) · `gnomon-graph-viewer`

### [Element cards](http://localhost:3000/design-system#content/diagram.card) · `diagram.card`

Use `ElementCard` for a node or relation. Inspect its name, description, endpoints, links and changes. Move the pointer into the card to read it, then use Escape to dismiss it. On touch, tap the subject and use the copy control where the card offers it.

Example states · `map`, `erd`, `events`, `viewer-map`, `compare`

Source · [ElementCard.tsx](../../packages/gnomon-graph-viewer/src/shared/ElementCard/ElementCard.tsx) · [useHoverCard.ts](../../packages/gnomon-graph-viewer/src/lib/useHoverCard.ts) · `gnomon-graph-viewer`

### [Fields in a card](http://localhost:3000/design-system#content/diagram.fields) · `diagram.fields`

Expand `FieldList` below the element details. Hover a field or tap its row to inspect the type and description. In a comparison, read the field signs and counts before collapsing the list.

Example states · `map`, `erd`, `use-cases`, `lifecycles`, `events`, `viewer-map`, `compare`

Source · [ElementCard.tsx](../../packages/gnomon-graph-viewer/src/shared/ElementCard/ElementCard.tsx) · `gnomon-graph-viewer`

### [Lifecycle preview](http://localhost:3000/design-system#content/diagram.miniature) · `diagram.miniature`

Show `LifecycleMiniature` when the subject has a lifecycle. Short diagrams retain their natural width and longer ones fit the preview. Open the full lifecycle for detailed inspection.

Example states · `map`, `erd`, `use-cases`, `lifecycles`, `events`, `viewer-map`, `compare`

Source · [LifecycleMiniature.tsx](../../packages/gnomon-graph-viewer/src/shared/ElementCard/LifecycleMiniature.tsx) · `gnomon-graph-viewer`

### [Diagram change card](http://localhost:3000/design-system#content/diagram.diff-card) · `diagram.diff-card`

Select a change directly or use **Next change**. The card follows the selected element as the step advances. Dismiss it with Escape or an outside click. Keep it attached to the drawing that supplied the change.

Example states · `map`, `erd`, `use-cases`, `lifecycles`, `viewer-map`, `compare`

Source · [DiffCard.tsx](../../packages/gnomon-graph-viewer/src/components/history/DiffCard/DiffCard.tsx) · [useGraphvizChangeStepping.ts](../../packages/gnomon-graph-viewer/src/lib/useGraphvizChangeStepping.ts) · `gnomon-graph-viewer`

### [Diagram difference details](http://localhost:3000/design-system#content/diagram.diff-body) · `diagram.diff-body`

Use `DiffBody` in a drawing’s detail card. Show each property path and group related parts. Strike an old value beside its replacement. Check additions, removals and a change confined to the parts.

Example states · `map`, `erd`, `use-cases`, `lifecycles`, `events`, `viewer-map`, `compare`

Source · [DiffCard.tsx](../../packages/gnomon-graph-viewer/src/components/history/DiffCard/DiffCard.tsx) · `gnomon-graph-viewer`

### [Diagram change signs](http://localhost:3000/design-system#content/diagram.status) · `diagram.status`

Use the drawing’s `StatusIcon` for a change in the card header. Supply the status title and alternative text. It uses the same production signs as the filter legend, including the unchanged sign.

Example states · `map`, `erd`, `use-cases`, `lifecycles`, `events`, `viewer-map`, `compare`

Source · [StatusIcon.tsx](../../packages/gnomon-graph-viewer/src/components/history/DiffCard/StatusIcon.tsx) · [erdFilterPresence.ts](../../packages/gnomon-graph-viewer/src/lib/erdFilterPresence.ts) · `gnomon-graph-viewer`

### [Connected elements](http://localhost:3000/design-system#content/diagram.neighbors) · `diagram.neighbors`

In Use cases and Lifecycles, point at a node to light its neighbors and adjoining links. Point at a link to identify its two ends. On leaving the drawing, verify that the highlighting clears.

Example states · `use-cases`, `lifecycles`, `viewer-map`, `compare`

Source · [useCaseHover.ts](../../packages/gnomon-graph-viewer/src/lib/useCaseHover.ts) · `gnomon-graph-viewer`

## Read history and room information in the standalone viewer

### [History legend](http://localhost:3000/design-system#content/diagram.legend) · `diagram.legend`

Open the information control in the version picker. Use the legend to interpret point styles and release flags and to find keyboard shortcuts. Close the legend to return to the track.

Example states · `viewer-map`, `compare`

Source · [TrackLegend.tsx](../../packages/maxitor/maxitor-web/client/src/components/history/VersionPicker/TrackLegend.tsx) · `maxitor-client`

### [Version details](http://localhost:3000/design-system#content/diagram.version-tip) · `diagram.version-tip`

Hover a point to inspect the author, size of the change, review state and availability. Distinguish a release attached to that point from a carried flag. Use the explanation on a refused version to understand why it cannot be selected.

Example states · `viewer-map`, `compare`

Source · [VersionTip.tsx](../../packages/maxitor/maxitor-web/client/src/components/history/VersionTrack/VersionTip.tsx) · `maxitor-client`

### [Version messages](http://localhost:3000/design-system#content/diagram.version-message) · `diagram.version-message`

Read the selected version’s message and references in the picker. Compare the A and B messages side by side or stacked on a phone. Scroll a long message while keeping the selection available.

Example states · `viewer-map`, `compare`

Source · [VersionMessage.tsx](../../packages/maxitor/maxitor-web/client/src/components/history/VersionMessage/VersionMessage.tsx) · `maxitor-client`

### [Participant details](http://localhost:3000/design-system#content/diagram.participant) · `diagram.participant`

Open a participant’s card to see their page and followers. Use your own card to rename yourself. Choose another participant to go to their page, follow them or switch whom you follow. Stop following to regain control of your view.

Example states · `viewer-map`, `compare`

Source · [ParticipantCard.tsx](../../packages/maxitor/maxitor-web/client/src/rooms/ParticipantCard/ParticipantCard.tsx) · `maxitor-client`

### [Room invitation](http://localhost:3000/design-system#content/diagram.invite) · `diagram.invite`

Show the link and its audience in `InviteCard`. The desktop **Copy link** action can copy on opening. A phone can offer the system share sheet. When neither sharing nor clipboard access is available, keep the link selectable for manual copying.

Example states · `viewer-map`, `compare`

Source · [InviteCard.tsx](../../packages/maxitor/maxitor-web/client/src/rooms/InviteCard/InviteCard.tsx) · `maxitor-client`

### [Room notices](http://localhost:3000/design-system#content/diagram.room-banner) · `diagram.room-banner`

Keep room, model and page events above the viewer workspace. The sample reports that a room ended. Dismiss the banner or use **Open room** when offered to begin another local example.

Example states · `viewer-map`, `compare`

Source · [RoomBanner.tsx](../../packages/maxitor/maxitor-web/client/src/rooms/RoomBar/RoomBanner.tsx) · `maxitor-client`

The [Notes walkthrough](../../packages/maxitor/maxitor-core/web/scripts/design-system-notes.mjs) compares the working pages with their examples. The [drawing checks](../../packages/maxitor/maxitor-core/web/scripts/design-system-diagrams.mjs) cover card details, comparisons and navigation across families.
