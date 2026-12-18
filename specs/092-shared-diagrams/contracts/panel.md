# Contract · Maxitor page, camera and Follow

[Plan](../plan.md) · [Drawing API](viewer.md) · [Host responsibilities](../../../docs/plugins/responsibilities.md) · [Native Follow](../../088-presence-following/spec.md)

## Where an interaction starts

| Concern | In the current viewer | In a Maxitor plugin |
| --- | --- | --- |
| Source and version | Existing address, scope and history readers | Gateway-authorized fixture and the native Now selection |
| Page and tools | Existing shell and keyboard bindings | One `PanelDocument` and `PanelPage` per Maxitor page frame with the standard filter, layer, bar and detail slots |
| Pan, zoom and fit | Existing SVG and Sigma behavior | `MaxitorCanvas` handles gestures and shared frames. The diagram projects the camera once. |
| Participants, focus, return and pointer feedback | Preserve the viewer's present host adapter | Existing presence and Follow only. The diagram supplies visible targets, bounds and local hit tests. |
| Navigation and details | Existing application actions | Native page navigation and `readCard` under the current participant's authority |

Use the same fixed family definitions on both paths. Reuse [panel controls](../../../packages/maxitor-panel/src), existing glyphs, style tokens, `StatusDisk`, `StatusIcon` and `changeFilterRows`. Share missing production icons through the panel, keeping the original shapes. An unavailable status retains its sign and count. No extra shell, toolbar, invitation flow, subscription, socket or room membership.

## Panes and commands

1. Read `useMoment` inside the frame. In both examples Now resolves to revision B. Apply the [access check](fixtures.md#access-to-revision-a-only) without substituting A. Diff with `at=B` and `against=A` reads before A and after B. In split A receives A as its own date and B as the other date. B receives the reverse. Resolve by pane role and native selection, including a null Now. Never sort two dates to decide the direction.
2. Use the existing [side panels](../../../packages/maxitor/maxitor-core/web/components/frame/SidePanels.tsx) for split and the phone switch. Preserve each side's selection, layout and original values. Publish comparison counts once from Diff or the designated B pane. Register exactly one step handler for a supported view. A step key consumed by the shell cannot also pan.
3. In a two-region exercise give each region its own size, focus target, canvas state and drawing. Bind shared controls and frame publication only to the active region in that pane. Switching focus restores that region's tools and position. `usePanelHidden` suspends hidden work. Page controls, editable fields and unrelated keyboard events retain native behavior.
4. Use the host's existing page state for permitted, non-sensitive display choices. Keep `at`, `from`, `mode` and reserved underscore names with the shell. Bound the safe query to the existing limit of 2,048 characters. Do not put secrets, record details or unverified object IDs in that query. Never use it as proof of access.

## Camera agreement

Start with the existing [canvas](../../../packages/maxitor-panel/src/canvas/MaxitorCanvas.tsx) and [camera math](../../../packages/maxitor-panel/src/canvas/camera.ts). Implement the projection in the package adapter first. Change the shared panel only if a diagram test demonstrates that the existing binding cannot represent a required position. Keep any such addition optional and verify existing consumers. Preserve the native frame shape and server validation.

- Work in region-local CSS pixels. Measure the content rectangle after changing panels, phone orientation, device scale, folds and visibility. Apply insets once. Recalculate a visible object's bounds before publishing or accepting the next hit.
- For SVG apply the scene transform once. For WebGL keep the viewport untransformed and project the absolute center and zoom into Sigma. Disable parallel native gestures and automatic camera feedback in the plugin. Retain progressive reads based on the projected viewport.
- The canvas frame accepts zoom 0.1 through 4. Existing SVG views can cover 0.005 through 2.5. Preserve native viewer limits. For a wider diagram range use a paired monotone log-scale mapping between its actual zoom endpoints and the frame endpoints at the plugin's frame boundary. Decode before gesture math or rendering. Keep the actual scene center, origin and viewport consistent on both ends. Test min, fit, fractional and max zoom, focal point, round trip and return. A silent clamp or an extra parent transform fails.
- Distinguish local gestures, explicit host commands and received frames. Only the first can publish a new gesture. Compare the hit at press and release even during pointer capture. Cancel selection on drag, pinch, cancellation or an intervening input change.

## Object positions and permission

Use the [existing anchor mechanism](../../../packages/maxitor-panel/src/canvas/useAnchors.ts). Generate stable opaque ASCII tokens such as `d:` plus the hex digest of a canonical tuple of family, scope, region, kind, full object or edge ID and occurrence. Keep page, pane and moment in native context. An instance-only DOM prefix cannot identify a peer's object. Stay within 200 characters, the allowed letters, digits and `_.:-`, and eight ancestors. Detect ambiguous tokens during preparation.

For SVG expose scoped `data-room-anchor` targets and current bounds. For WebGL provide equivalent projected hit locations for visible objects and edges. Make them discoverable by both local hit testing and the receiving [group pointer resolver](../../../packages/maxitor-panel/src/canvas/GroupPointers.ts). Use the intended pane and region across bundle boundaries. Avoid a document-wide first canvas query, an invisible DOM copy of the entire graph or a plugin-only registry. Resolve the fractional point against the recipient's current bounds. Suppress unresolved, hidden, stale or denied targets.

Use [Follow contract v1](../../../docs/plugins/tutorial/12-presence-and-following.md) for record checks and [fixture reads](fixtures.md) for details. An unauthorized record must never turn into a page-background coordinate. A remote pointer, focus or click can show feedback only. A shared card resolves again for its reader. On revocation remove the card, contents, location and pending work immediately.

## Native behavior to verify

Anna leads. Boris starts Follow on a standard Maxitor page and follows Anna into the plugin from a differently sized viewport. Vera stays independent. Exercise every family in both plugins, including split and phone, pointer movement, plain wheel, modifier zoom, pinch, drag, fit, focus, click, selection, filters, resize and a panel change. Count a single consumer effect per gesture and zero outgoing echoes. Boris can explore temporarily and return to the most recent frame. His following tab stays read-only. Check active-tab changes, reconnect within the current Follow window and Stop. Leave the timeout policy to Maxitor. Vera's page, data, camera and feedback stay unchanged.

Check the [two access decisions](../../../docs/plugins/core-api.md#follow-support-and-record-access) separately.

- **Page denied.** When Anna opens a page Boris cannot access, Maxitor keeps him on his last permitted page. Boris's tab stays read-only and follows Anna again as soon as she opens a page he can access.
- **Record denied on an accessible page.** Follow continues on that page. Hide the record's card, selection, focus, pointer and click feedback. Other permitted records remain available. For a [restricted Diff](fixtures.md#follow-in-diff), withhold the comparison even if Boris can open one revision independently.
