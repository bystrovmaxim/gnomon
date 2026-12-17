# Plug a drawing into Maxitor

[Setup](setup.md) · [Contract and defaults](api.md) · [Two regions](examples/interactions.tsx)

## Choose the host

The existing viewer supplies a workspace, a camera callback, a reader and navigation callbacks to `Diagram`. Keep its source selector, saved links and room bindings intact. A plugin uses `DiagramPanel` inside its existing panel document. It shares Maxitor's Now, canvas, card preference and Follow connection. Each plugin bundles its own reviewed renderer release.

Use `tests/shared_diagrams/plugin/web` in the source checkout as the worked plugin. The example authoring tree feeds both installable packages. The complete page lives in `app/[org]/DiagramPage.tsx`, the reader in `app/[org]/reader.ts` and the routes in `links.ts`. The [small example](examples/interactions.tsx) demonstrates the drawing slots inside an existing page. Use the complete page to see the history declaration, control registration and router.

## Open an authorized drawing

1. Resolve the active organization, page and permitted graph on the host. Use a stable route from the navigation tree. Map bookmarks to known scopes. A URL parameter or a follower's target cannot grant access to an object.
2. Use `useMoment()` and pass the active `at`, `against` and `side` to [revisionsFor](../src/panel/DiagramPanel.tsx). Create the input and a workspace for that page, source, region and ordered revision choice. Memoize both during unrelated renders. Invalidate them on access changes.
3. Construct a reader bound to this organization and workspace. Route the operation to the plugin's own server. The example uses same-origin requests with an abort signal, disables response caching and rejects redirects. Send the selected side and ordered revision keys. The server checks the session, organization, page, both revisions when comparing, and the actual requested record.
4. Unwrap the response to its [typed result](api.md#serve-reads). Check the signal again after decoding. Call `workspace.anchors.remember(body.revisions, kind, value)` with the server's resolved revision identity and the permitted result. A superseded request must never populate a new page's anchors.
5. Render the client component in a parent with a real height. The example uses a client-only dynamic import for the panel drawing. Pass `input`, `read`, `workspace` and `active`. For navigation, check read-only state, map known scopes to panel routes and let the panel router open them. The map's ERD shortcut opens the application ERD.
6. Call `useDiagramControls` and `useDiagramPage` for the active workspace. Give the page their filters, bar and stepper, the history description and `workspace.anchors.readCard`. Publish one toolbar. Keep tree navigation in the shell. Zoom, fit, card controls, layout choices and filters come from the library and the panel.

## Now and comparison

Declare the existing page history and milestone action. The demo uses `list_diagram_milestones` and offers Diff and Side by side only when both captured revisions are available. The page owns the time scale. A drawing never writes milestones.

| Moment seen by this pane | Resolved request |
| --- | --- |
| at null, against null, no side | One at now |
| at B, against null, no side | One at B |
| at B, against A, no side | Diff from A to B |
| at A, against B, side a | Left pane of A → B |
| at B, against A, side b | Right pane of A → B |

Here A and B denote graph revisions. Both demo plugins contain both revisions. Reversing the pair changes the interpretation of added and removed. Keep equal revisions valid. The active Diff or the b half publishes counts and the change stepper. The a half must not register a second keyboard handler. A missing object on one side is a valid comparison case. A denied version requires an access check and removal of stale data.

## Follow and resize

`DiagramPanel` connects the live [surface](../src/shared/diagramSurface.ts) to [Maxitor's camera projection](../src/panel/camera.ts). A view is a diagram centre and zoom. The panel camera stores a viewport translation and zoom. The projection converts between these using the current viewport size, drawing units and axis direction. Raw screen coordinates from one viewport are unsuitable in another. Leave this conversion to the panel. In the viewer use `camera` to bind the live surface, unsubscribe from the previous one and handle null on teardown.

For two independent diagrams, use separate region names, workspace prefixes, readers and refs. Set `active` on the region that has focus or received the pointer. Only that region supplies the active camera and controls. A hidden or zero-sized pane must regain a positive size before a useful fit. Wait for the surface and positive bounds before locating a target. Avoid a new input on every resize.

In a disposable organization, open two different viewport sizes plus a third independent profile. Follow the first reader from the second. Move over the same invitation state, pan and zoom, then temporarily explore on the follower. Return, reconnect and stop following. Look for the marker relative to the matching state, the same diagram centre, a working independent third tab and no gesture echoed back to the leader. Intermediate positions may be combined. Compare the received samples and delays as well as the final position. A closed or denied pane must leave no stale selection behind.

## Selection, cards and keyboard

- Keep stable IDs for fields, repeated nodes, ports and edges. Select the invitation field `accepted_user` and click empty space. Expect one selected target and one clear. A drag cancels the click. Keep the full occurrence for ambiguous targets.
- Bind [anchors](../src/panel/anchors.ts) only to the current page. Send opaque occurrence keys through Maxitor. The receiving reader resolves its own permitted card. Keep raw IDs and private labels local. If the follower lacks record access, hide that card and pointer. If the page is inaccessible, retain the last permitted page.
- Respect personal hover-card preferences and the panel's read-only state. A transient detail error leaves the surrounding drawing usable. An authorization failure clears focus, anchors, cached pair reads and the layout client. Recreate the authorized page after access is restored.
- Use the existing focusable controls and accessible names. With a use case domain folded, focus its box and press Enter. Press Space on the heading to fold it. Dragging pans. In comparison, use the shell's Shift and arrow shortcuts to step through changes. Check focus after switching panes and after closing a card. Typing in an editable control must not trigger drawing shortcuts.

## Styling and assets

The [drawing entry](../src/shared/Diagram.tsx) loads [scoped CSS](../src/shared/diagram.css). Keep the host's panel styles, typography and light and dark theme tokens. Reuse the production role [actor](../src/assets/useCaseRoleActor.svg), existing toolbar glyphs and Maxitor change signs. Use the panel's change rows and status icons so an absent change kind keeps its sign. Preserve each control's label and enabled state.

Bundle the Graphviz WebAssembly dependency, Sigma, the drawing sources and asset URLs with the consumer. Keep the [ERD worker](../src/erd/erdLayout.worker.ts) available as a module URL relative to the [layout client](../src/lib/erdLayoutClient.ts). The client can fall back to page layout if worker creation fails. Verify successful worker loading separately from a visible drawing. Check the built application under its real asset prefix. Keep the production asset and origin policy intact.

## Clean up and troubleshoot

Unmount the region or call `release()` when closing it. Abort outstanding reads, discard stale replies and unsubscribe external camera listeners. Dispose any host-owned layout client when its last user leaves. Clear transient state when permissions, identity or source change. For a retryable primary read use Retry or the handle's `retry()` after the cause has been corrected. An invalid input needs a new input. A denial needs fresh authority.

| Symptom | What to check |
| --- | --- |
| No drawing or no fit | Check the measured parent and active pane, the scope and its required fields, then the primary read and worker requests. |
| Missing toolbar icons or duplicate controls | Verify tokens, assets and panel styles in the built package. Register controls once for the active workspace. |
| Blank card or pointer on a permitted page | Check the resolved pair, the occurrence, the current signal and the receiving reader's record permissions. Never send a leader's card as a fallback. |
| Stale picture after switching revisions | Replace the mount and workspace for the new authority or generation. Check abort handling after decoding. |
| Missing comparison or double stepping | Verify permission for both revisions and the page's history declaration. Publish the stepper from only the designated pane. |
| Install rejected | Compare the external pin, staged files, wheel checksum and catalog version. Rebuild from reviewed inputs. Keep the installer checks enabled. |
| Stand confirms no sign-in | Check the loopback URL and the outbox path of the running checkout. Keep local credentials and temporary session files out of reports. |
