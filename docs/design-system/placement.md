# Placement

[Design system](README.md) · [Open Placement in the catalog](http://localhost:3000/design-system#placement) · [Review](review.md)

The core owns the top row and navigation. The page supplies [controls](page-controls.md) through `PanelPage` and draws [content](content.md) on the canvas. Open a heading to try its example. Use **Example state** for a different starting point, **Expand** for a full window and **Reset** to start over.

## Find the right slot

| Surface | Desktop | Phone |
| --- | --- | --- |
| [Frame](frame.md) | Organization, path, presence, [time](time.md) and account above the page | Tree button at the left, room for time and account |
| Filters | Upper left | **Filters** button at upper left opens a bottom sheet |
| Layers | Top center | Same rail with compact icons or scrolling labels |
| Zoom and page tools | Lower left, zoom first | Lower left, with **More** for over three section items |
| Page actions | Upper right at Now or for an offered milestone action | Right side above the bottom toolbar |
| Change stepper | Takes the action slot during a comparison | Same phone slot, with the list opening upward |
| Return to the leader’s view | Lower right for a detached follower | Lower right, with space reserved beside the toolbar |

Check the page at 1360 × 840 and 375 × 812. The panel and core switch to their phone arrangement at 520 px or less. A page inside a frame gets the available panel area. Check its own width and height after opening navigation or switching comparison mode.

## Keep the workspace in place

Start with `default`. Choose `scale` to open the timeline or `side` to compare adjacent moments. These states belong to the frame. Use Tab to move through its buttons, Enter or Space to activate one and Escape to dismiss an open surface.

### [Workspace top row](http://localhost:3000/design-system#placement/top-row) · `core.top-row`

Let `TopRow` supply navigation, presence, time and the account menu. An empty presence slot takes no room. At phone width, the organization and path give the moment more space. Check **Now** and both step buttons with several people present. Open the tree, focus a row and press Escape to return to the menu button.

Example states · `default`, `scale`, `side`

Source · [TopRow.tsx](../../packages/maxitor/maxitor-core/web/components/frame/TopRow.tsx) · [TopRowView.tsx](../../packages/maxitor/maxitor-core/web/components/frame/TopRowView.tsx) · [Frame.tsx](../../packages/maxitor/maxitor-core/web/components/frame/Frame.tsx) · [frame.css](../../packages/maxitor/maxitor-core/web/components/frame/frame.css) · [index.ts](../../packages/maxitor-tokens/index.ts) · `maxitor-core-web`

### [Return to the leader’s view](http://localhost:3000/design-system#placement/return-camera) · `core.return-camera`

Show the frame’s return button while the follower is detached and has a leader. It matches the toolbar button height. In a narrow split the toolbar can scroll to keep its commands reachable. Tab to the button, check its focus ring and activate it to rejoin the leader’s camera. The button then disappears.

Example states · `default`, `scale`, `side`

Source · [PresenceView.tsx](../../packages/maxitor/maxitor-core/web/components/frame/PresenceView.tsx) · [Frame.tsx](../../packages/maxitor/maxitor-core/web/components/frame/Frame.tsx) · [PageFrame.tsx](../../packages/maxitor/maxitor-core/web/components/frame/PageFrame.tsx) · [returnToolbar.ts](../../packages/maxitor/maxitor-core/web/components/frame/returnToolbar.ts) · [frame.css](../../packages/maxitor/maxitor-core/web/components/frame/frame.css) · `maxitor-core-web`

### [Workspace background](http://localhost:3000/design-system#placement/panel-background) · `core.panel-background`

Leave the frame’s dotted background visible on the organization home and while the transparent page document is waiting. The mounted canvas covers this fallback. Pan and zoom one region. Its single visible field of dots moves and changes spacing with its camera. Adjacent regions and the frame stay still.

Example states · `default`, `scale`, `side`

Source · [frame.css](../../packages/maxitor/maxitor-core/web/components/frame/frame.css) · [Panel.tsx](../../packages/maxitor/maxitor-core/web/components/frame/Panel.tsx) · [SidePanels.tsx](../../packages/maxitor/maxitor-core/web/components/frame/SidePanels.tsx) · `maxitor-core-web`

### [Route change navigation](http://localhost:3000/design-system#placement/stepper) · `core.stepper`

In **One**, offer current page actions at Now or the supplied action at an exact milestone. In **Diff**, route Shift with Up or Down to the comparing page. In **Side by side**, route it to B. `ComparedFrames` forwards `panel.step` and the page renders the stepper. Text inputs and sliders retain their keys. With no change entries the stepper stays hidden.

Example states · `default`, `scale`, `side`

Source · [Frame.tsx](../../packages/maxitor/maxitor-core/web/components/frame/Frame.tsx) · [SidePanels.tsx](../../packages/maxitor/maxitor-core/web/components/frame/SidePanels.tsx) · [PageFrame.tsx](../../packages/maxitor/maxitor-core/web/components/frame/PageFrame.tsx) · [keys.ts](../../packages/maxitor-panel/src/keys.ts) · [PanelPage.tsx](../../packages/maxitor-panel/src/PanelPage.tsx) · [shell.css](../../packages/maxitor-panel/src/shell/shell.css) · [address.ts](../../packages/maxitor-panel/src/shell/address.ts) · `maxitor-core-web`

## Compose a page

### [Panel document](http://localhost:3000/design-system#placement/document) · `panel.document`

Use `PanelDocument` at the page document boundary. It loads tokens, shared styles and `PanelProvider`. Keep the background transparent so the frame can show through during loading. Give catalog pages only local sample routes and messages. Keep draft recovery off and keep the sample’s card preference local to the example.

Example states · `default`

Source · [PanelDocument.tsx](../../packages/maxitor-panel/src/PanelDocument.tsx) · [PanelProvider.tsx](../../packages/maxitor-panel/src/PanelProvider.tsx) · [panel.css](../../packages/maxitor-panel/src/panel.css) · `@maxitor/panel`

### [Page shell](http://localhost:3000/design-system#placement/page) · `panel.page`

Pass `filters`, `layers`, `bar` and `actions` to `PanelPage`. Put `MaxitorCanvas` inside it with scene bounds for the content. The shell measures controls to reserve space for fitting. In **Comparison**, pass a stepper for the available changes and let the shell suppress actions. In **Read only**, verify that **New note** is unavailable.

Example states · `default`, `filters`, `empty`, `compare`, `readonly`

Source · [PanelPage.tsx](../../packages/maxitor-panel/src/PanelPage.tsx) · [ShellContext.tsx](../../packages/maxitor-panel/src/shell/ShellContext.tsx) · [shell.css](../../packages/maxitor-panel/src/shell/shell.css) · `@maxitor/panel`

### [Dialogs, sheets and popups](http://localhost:3000/design-system#placement/overlays) · `panel.overlays`

Keep dialogs and menus in screen coordinates. In the phone example open **Filters**, then **From**, focus **Cancel** and press Escape. The date sheet closes and focus returns to From. Reopen it, choose **April review** and apply. **Done** returns focus to Filters. Reopen the sheet to check the bounds. For a dialog, type with the keyboard open and scroll to its actions while the canvas stays still.

Example states · `default`, `filters`, `empty`, `dialog`, `compare`

Source · [shell.css](../../packages/maxitor-panel/src/shell/shell.css) · [panel.css](../../packages/maxitor-panel/src/panel.css) · [pickers.css](../../packages/maxitor-panel/src/pickers/pickers.css) · [compare.css](../../packages/maxitor-panel/src/compare/compare.css) · `@maxitor/panel`

For an ordinary page, fit the scene after the viewport has a usable size. Hide and show the region and rotate a phone to check the initial fit. A `DataTable` inside the scene uses the existing canvas. It supplies its own only when the caller provides none. Empty and loading messages still belong to the same content area.

## Choose the diagram host

The map, ERD, use cases, lifecycles and events each own a camera. Use the existing projection for the drawing and keep the shared controls in the host. Adding a second canvas around a diagram creates competing camera gestures and backgrounds. The [example binding](../../packages/maxitor/maxitor-core/web/components/design-system/DiagramExamples.tsx) shows both host paths.

### [Diagram in a plugin panel](http://localhost:3000/design-system#placement/diagram.panel) · `diagram.panel`

Create the panel workspace with `createPanelWorkspace`. Derive the revision input with `revisionsFor`, give `PanelPage` the controls from `useDiagramControls` and the stepper from `useDiagramPage`, then mount `DiagramPanel` in the content region. The active drawing publishes its controls. In a split, B supplies counts and change steps. Try a read-only panel with personal hover cards suppressed.

Example states · `map`, `erd`, `use-cases`, `lifecycles`, `events`, `compare`

Source · [DiagramPanel.tsx](../../packages/gnomon-graph-viewer/src/panel/DiagramPanel.tsx) · [camera.ts](../../packages/gnomon-graph-viewer/src/panel/camera.ts) · [tools.tsx](../../packages/gnomon-graph-viewer/src/panel/tools.tsx) · `gnomon-graph-viewer`

### [Drawing region](http://localhost:3000/design-system#placement/diagram.region) · `diagram.region`

Use `Diagram` with its workspace, typed reader, scope and revisions. Keep a distinct region identity for each independently movable view. Select an element, clear it on empty space, then drag without selecting. Switch away and back to verify that hidden regions recover cleanly. Release the old drawing and cancel its reads when replacing it.

Example states · `map`, `erd`, `use-cases`, `lifecycles`, `events`, `viewer-map`, `compare`

Source · [Diagram.tsx](../../packages/gnomon-graph-viewer/src/shared/Diagram.tsx) · [lifetime.ts](../../packages/gnomon-graph-viewer/src/shared/lifetime.ts) · [workspace.ts](../../packages/gnomon-graph-viewer/src/shared/workspace.ts) · `gnomon-graph-viewer`

Use `viewer-map` for the standalone host. The five family states select a diagram in the panel. `compare` selects captured revisions. The viewer controls below belong to [the standalone example](../../packages/maxitor/maxitor-core/web/components/design-system/ViewerExamples.tsx). Its room controls operate on [sample people](../../packages/maxitor/maxitor-core/web/components/design-system/viewerRoom.tsx).

## Arrange the standalone viewer

### [Viewer layout](http://localhost:3000/design-system#placement/diagram.layout) · `diagram.layout`

Let `MainLayout` reserve the viewer’s top row and navigation area. Collapse the desktop sidebar to a rail and expand it again. The top row compacts below 1000 px. On a phone, use the menu button to open the temporary drawer and choose a drawing.

Example states · `viewer-map`, `compare`

Source · [MainLayout.tsx](../../packages/maxitor/maxitor-web/client/src/components/layout/MainLayout/MainLayout.tsx) · [App.tsx](../../packages/maxitor/maxitor-web/client/src/app/App.tsx) · `maxitor-client`

### [Viewer workspace](http://localhost:3000/design-system#placement/diagram.workspace) · `diagram.workspace`

Bind a selected diagram and revision choice to `DiagramWorkspacePage`. With no diagram selected the workspace shows its empty area. Open a drawing from the sidebar, then inspect one revision and a comparison. Keep a refused revision or a history with no versions distinct from an empty selection.

Example states · `viewer-map`, `compare`

Source · [DiagramWorkspacePage.tsx](../../packages/maxitor/maxitor-web/client/src/components/pages/DiagramWorkspacePage/DiagramWorkspacePage.tsx) · [viewerWorkspace.ts](../../packages/maxitor/maxitor-web/client/src/api/viewerWorkspace.ts) · [App.tsx](../../packages/maxitor/maxitor-web/client/src/app/App.tsx) · `maxitor-client`

### [Side-by-side viewer](http://localhost:3000/design-system#placement/diagram.halves) · `diagram.halves`

`SideBySide` places A on the left and B on the right, each with its own layout. Use **Track** in the B header to locate counterparts. On a phone B appears first. Switch to A and back. The phone switch is personal to the reader.

Example states · `viewer-map`, `compare`

Source · [SideBySide.tsx](../../packages/maxitor/maxitor-web/client/src/components/diagrams/SideBySide/SideBySide.tsx) · `maxitor-client`

### [Follow an active participant](http://localhost:3000/design-system#placement/diagram.follow) · `diagram.follow`

Use `FollowFrame` to show the leader’s color and name around the workspace. Check that the reader can reach the stop control by keyboard and leave Follow from this view. The sample starts with a local leader.

Example states · `viewer-map`, `compare`

Source · [FollowFrame.tsx](../../packages/maxitor/maxitor-web/client/src/rooms/FollowFrame/FollowFrame.tsx) · `maxitor-client`

### [Participant pointers](http://localhost:3000/design-system#placement/diagram.pointers) · `diagram.pointers`

Place `PointerLayer` over the matching viewer surface. Keep pointers attached to drawing coordinates as the camera moves. Check mouse pointers, touch rings, click ripples and the edge arrow for an off-screen position. Toggle pointer visibility in the room controls.

Example states · `viewer-map`, `compare`

Source · [PointerLayer.tsx](../../packages/maxitor/maxitor-web/client/src/rooms/PointerLayer/PointerLayer.tsx) · `maxitor-client`

## Check a change

1. Start with **Page shell** at Now. Pan and zoom until the cards move beneath the fixed controls. Fit the scene and verify the four corners and top rail.
2. Switch to **Comparison** and check that the change count occupies the action slot alone. Open the list, move focus to a row and press Escape to return to the count.
3. Try **Side by side** in the frame. Move one side, then check the other. On a phone, switch between A and B. Check the visible page after dismissing its keyboard and nested sheets.
4. Open each diagram family. Check that the active region alone responds to its toolbar and that the frame background remains visible on a page without a canvas.

The [placement tests](../../packages/maxitor/maxitor-core/web/scripts/design-system-placement.mjs) compare styles and focus with the working application. The [background tests](../../packages/maxitor/maxitor-core/web/scripts/design-system-backgrounds.mjs) check moving dots, independent regions and the fallback. Record the affected consumers and test results in the [review](review.md).
