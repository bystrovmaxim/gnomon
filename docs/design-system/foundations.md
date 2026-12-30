# Foundations

[Design system](README.md) · [Open Foundations in the catalog](http://localhost:3000/design-system#foundations) · [Review](review.md)

Start with a control that already does the job. Its CSS reads the shared custom properties from `@maxitor/tokens`. When composing a page, use the same property for the same role. For example, `var(--mx-surface-glass)` lets content show through a filter, while `var(--mx-surface)` gives a card a solid background.

Each example opens a grid on a canvas. A tile shows the current value. Select it to read the property name and see the chosen sample. Tab brings a tile into view and Enter or Space selects it. On a phone, tap a tile in the two-column grid. Use **Fit** to see a long set at once and **Zoom in** to inspect a value. The toolbar stays fixed as you move the scene.

## Color and depth

### [Ink and surfaces](http://localhost:3000/design-system#foundations/ink) · `tokens.ink`

The tree uses `--mx-sidebar`, a card uses `--mx-surface` and the canvas uses `--mx-canvas`. Use the ink and muted text samples to check a title and its secondary label. Move over a row, then select it to check the two fills.

Example states · `default`

Source · [tokens.css](../../packages/maxitor-tokens/tokens.css) · `@maxitor/tokens`

### [Feedback colors](http://localhost:3000/design-system#foundations/feedback) · `tokens.feedback`

Pair a state with its message or sign. For example, the address check on the registration form pairs **free** with a check mark and **taken** with a cross. Compare `--mx-ok`, `--mx-warn` and `--mx-bad` with the separate outlines for an error or a disk.

Example states · `default`

Source · [tokens.css](../../packages/maxitor-tokens/tokens.css) · `@maxitor/tokens`

### [Color palette](http://localhost:3000/design-system#foundations/palette) · `tokens.palette`

Use a name from `PALETTE` for a person, organization or category. Select **Teal** to see it on a person’s disk. In code, `paletteColour("teal")` returns `var(--mx-palette-teal)`. Panel rows fall back to grey when a name is missing or unknown.

Example states · `default`

Source · [tokens.css](../../packages/maxitor-tokens/tokens.css) · [index.ts](../../packages/maxitor-tokens/index.ts) · `@maxitor/tokens`

### [Radii](http://localhost:3000/design-system#foundations/radii) · `tokens.radii`

Trace corners to the component that draws them. Floating filters use `--mx-radius-xs`, a card uses `--mx-radius-md`, and a panel dialog uses `--mx-radius-lg`. Compare the round option with a person’s disk or a pill.

Example states · `default`

Source · [tokens.css](../../packages/maxitor-tokens/tokens.css) · `@maxitor/tokens`

### [Shadows and blur](http://localhost:3000/design-system#foundations/shadows) · `tokens.shadows`

Compare the ring around a disk, the shadow under floating filters and the stronger shadow under an open dialog. In a stack, check that the edge of the upper surface is visible. The glass behind a filter uses `--mx-blur`.

Example states · `default`

Source · [tokens.css](../../packages/maxitor-tokens/tokens.css) · `@maxitor/tokens`

## Type, spacing and layout

### [Type](http://localhost:3000/design-system#foundations/type) · `tokens.type`

Compare `--mx-font` for labels with `--mx-mono` for code. Check how a long value wraps in a table cell and how the tree shortens a long title. The table header uses `--mx-text-xs`, `--mx-weight-bold` and `--mx-tracking-caps` together.

Example states · `default`

Source · [tokens.css](../../packages/maxitor-tokens/tokens.css) · `@maxitor/tokens`

### [Spacing](http://localhost:3000/design-system#foundations/spacing) · `tokens.spacing`

Read `--mx-space-1` through `--mx-space-7` as a set of gaps and insets. A card uses `--mx-space-5` above and below its content and `--mx-space-6` at the sides. Check the gaps again after a line wraps.

Example states · `default`

Source · [tokens.css](../../packages/maxitor-tokens/tokens.css) · `@maxitor/tokens`

### [Frame and control sizes](http://localhost:3000/design-system#foundations/sizes) · `tokens.sizes`

Measure both the artwork and the area that responds to a tap. For example, a tree row uses `--mx-tree-row` on desktop and `--mx-tree-row-phone` on a phone. Compare the width of the full tree, its collapsed button slot and the phone drawer.

Example states · `default`

Source · [tokens.css](../../packages/maxitor-tokens/tokens.css) · `@maxitor/tokens`

## Surfaces and screen width

### [Shell layers](http://localhost:3000/design-system#foundations/stacking) · `tokens.stacking`

Select each layer to locate it in the sample stack. Within one page document, fixed filters, actions and the toolbar sit above the page at `--mx-layer-shell`. A dialog or calendar opens above them at `--mx-layer-shell-pop`. Check that a picker stays usable over the filters that opened it.

Example states · `default`

Source · [tokens.css](../../packages/maxitor-tokens/tokens.css) · `@maxitor/tokens`

### [Dot spacing and size](http://localhost:3000/design-system#foundations/dots) · `tokens.dots`

The frame supplies a fallback field. A visible canvas draws its own field so only one set of dots shows. On a panel canvas, **Fit** sets the interval to `--mx-dot-step`. Pan a short distance to check that the dots follow the scene, then zoom. At extreme scales the canvas doubles or halves the density. A drawing with its own projection controls its own field.

Example states · `default`

Source · [tokens.css](../../packages/maxitor-tokens/tokens.css) · [MaxitorCanvas.tsx](../../packages/maxitor-panel/src/canvas/MaxitorCanvas.tsx) · `@maxitor/tokens`

### [Phone breakpoint](http://localhost:3000/design-system#foundations/phone) · `tokens.phone`

Use `PHONE_MEDIA` for a script that follows the frame. It matches at 520 px and below, in step with `--mx-phone`. Check the frame at 521, 520 and 519 px. The sidebar becomes a drawer at 520 px. A layer rail can also respond to its own available width.

Example states · `default`

Source · [tokens.css](../../packages/maxitor-tokens/tokens.css) · [index.ts](../../packages/maxitor-tokens/index.ts) · `@maxitor/tokens`

## Pickers, comparison and time

### [Calendar and sheet tokens](http://localhost:3000/design-system#foundations/calendar) · `tokens.calendar`

Compare a selected day with the band between two dates and with an unavailable day. The page picker gives a day a taller cell on the phone sheet. Check the wheel row against its highlighted band and the sheet corners against the scrim.

Example states · `default`

Source · [tokens.css](../../packages/maxitor-tokens/tokens.css) · `@maxitor/tokens`

### [Comparison marks](http://localhost:3000/design-system#foundations/changes) · `tokens.changes`

Select an added, changed, removed or unchanged color to see its sign. Let `StatusIcon` or `StatusDisk` draw it. Build Changes rows with `changeFilterRows` so a missing status still has a sign and only its label fades. Compare that with a marked item’s halo and the fading of unchanged content.

Example states · `default`

Source · [tokens.css](../../packages/maxitor-tokens/tokens.css) · [index.ts](../../packages/maxitor-tokens/index.ts) · [status-disks.js](../../packages/maxitor-tokens/status-disks.js) · `@maxitor/tokens`

### [Moment pill](http://localhost:3000/design-system#foundations/moment) · `tokens.moment`

Look for the green live mark at **Now** and the blue past mark after moving back. Compare the closed and open pill, the dividers and a disabled arrow at the end of history. On phones the pill and the arrow buttons grow together.

Example states · `default`

Source · [tokens.css](../../packages/maxitor-tokens/tokens.css) · `@maxitor/tokens`

### [Time scale](http://localhost:3000/design-system#foundations/scale) · `tokens.scale`

Use the track samples to distinguish the grid, a drag selection, the selected comparison range and the hatched future. Compare the zoom and mode button heights at both widths. The phone sheet has a grip and a height limit so long content can scroll.

Example states · `default`

Source · [tokens.css](../../packages/maxitor-tokens/tokens.css) · `@maxitor/tokens`

### [Milestone tones](http://localhost:3000/design-system#foundations/tones) · `tokens.tones`

Choose a tone such as purple and inspect the point, tinted badge and caption together. The history declaration also supplies a look for the point, such as filled, hollow or dashed. See [Time](time.md) for what happens when someone picks a milestone.

Example states · `default`

Source · [tokens.css](../../packages/maxitor-tokens/tokens.css) · [protocol.ts](../../packages/maxitor-panel/src/protocol.ts) · `@maxitor/tokens`

### [Milestone details](http://localhost:3000/design-system#foundations/milestones) · `tokens.milestones`

Check a short badge against a long publication title. The compact tip, detailed card, legend and message each have their own dimensions. Review the message height with a long comment and the legend width with its keyboard instructions visible.

Example states · `default`

Source · [tokens.css](../../packages/maxitor-tokens/tokens.css) · `@maxitor/tokens`

### [Cross-panel emphasis](http://localhost:3000/design-system#foundations/comparison) · `tokens.comparison`

Trace the same item from A to B with **Track** on. Compare the side labels, the glow around the matching item and the note that explains a missing match. On a phone, switch back to B to find the tracking switch.

Example states · `default`

Source · [tokens.css](../../packages/maxitor-tokens/tokens.css) · `@maxitor/tokens`
