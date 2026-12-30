# Time

[Design system](README.md) · [Open Time in the catalog](http://localhost:3000/design-system#time) · [Review](review.md)

The [frame](frame.md) owns the selected moment. **Now** follows the latest time the organization can read, called its watermark. Choosing a past instant fixes the view at that UTC time. In a workspace address, `at` holds the chosen moment and its absence means **Now**. In a comparison, `from` is A and `at` is B. The page supplies history and declares the comparison modes it supports.

Use **Default** (`default`) for the control’s starting view, **Timeline** (`scale`) to open the picker and **Side by side** (`side`) to start with two pages. Open the pill if the picker is closed. The examples share a fixed **Now** of noon UTC on 30 April 2026. In **One**, choose `v4` and then `v5` to compare the rollback with the later fix. Use **Reset** to repeat the example.

Tab between buttons and use Enter or Space to activate one. Shift+Left and Shift+Right step through time. Shift+Up and Shift+Down step through changes in a comparison. Inputs, text areas, selects, editable text and sliders keep their own keys. **Move interval** also has its own arrow keys. On phones the same history opens in a sheet.

## The top row

### [Time scale](http://localhost:3000/design-system#time/scale) · `core.scale`

Supply the page’s history through `PanelPage`. The scale waits for the first watermark, then offers the time axis even on a page without history. A plugin’s bars follow the page filters. Milestones and their cards keep the scope of the open node. When the page changes, its own history replaces the previous one.

Example states · `default`, `scale`, `side`

Source · [Scale.tsx](../../packages/maxitor/maxitor-core/web/components/scale/Scale.tsx) · [scale.css](../../packages/maxitor/maxitor-core/web/components/scale/scale.css) · [Frame.tsx](../../packages/maxitor/maxitor-core/web/components/frame/Frame.tsx) · [bridge.ts](../../packages/maxitor/maxitor-core/web/components/scale/bridge.ts) · [source.ts](../../packages/maxitor/maxitor-core/web/components/scale/source.ts) · [fixtures.ts](../../packages/maxitor/maxitor-core/web/components/scale/fixtures.ts) · `maxitor-core-web`

### [Moment pill](http://localhost:3000/design-system#time/moment) · `core.moment`

The green mark means B or the single moment is live. Choose a past date to see the blue mark and a UTC label. The main button opens and closes the picker. In **One** on desktop the separate **Now** button returns from the past. Phones keep both arrows and hide the separate button and comparison suffix.

Example states · `default`, `scale`, `side`

Source · [Pill.tsx](../../packages/maxitor/maxitor-core/web/components/scale/Pill.tsx) · [Scale.tsx](../../packages/maxitor/maxitor-core/web/components/scale/Scale.tsx) · [scale.css](../../packages/maxitor/maxitor-core/web/components/scale/scale.css) · [moment.ts](../../packages/maxitor/maxitor-core/web/lib/moment.ts) · `maxitor-core-web`

### [Previous and next change](http://localhost:3000/design-system#time/moment-step) · `core.moment-step`

Press Shift+Left from **Now** to reach the last eligible milestone, or a bar end on a page with only bars. Shift+Right past the last change returns to **Now**. The arrows disable at the ends. In a comparison each step moves both bounds by the same amount. In the example, stepping back takes 14–30 April to 12–28 April. Shift+Right restores the original range.

Example states · `default`, `scale`, `side`

Source · [Pill.tsx](../../packages/maxitor/maxitor-core/web/components/scale/Pill.tsx) · [Scale.tsx](../../packages/maxitor/maxitor-core/web/components/scale/Scale.tsx) · [Frame.tsx](../../packages/maxitor/maxitor-core/web/components/frame/Frame.tsx) · [moment.ts](../../packages/maxitor/maxitor-core/web/lib/moment.ts) · [keys.ts](../../packages/maxitor-panel/src/keys.ts) · `maxitor-core-web`

### [Comparison counts](http://localhost:3000/design-system#time/comparison-counts) · `core.comparison-counts`

The page reports additions, removals and edits. The sample **Diff** starts with one of each. **Side by side** takes counts from B, including a zero for removals in this example. Pending counts leave the space empty. A zero total reads **no changes**. Phones keep that message and hide the numbers. **One** clears the counts.

Example states · `default`, `scale`, `side`

Source · [Scale.tsx](../../packages/maxitor/maxitor-core/web/components/scale/Scale.tsx) · [SidePanels.tsx](../../packages/maxitor/maxitor-core/web/components/frame/SidePanels.tsx) · [scale.css](../../packages/maxitor/maxitor-core/web/components/scale/scale.css) · `maxitor-core-web`

## Reading history

### [History picker](http://localhost:3000/design-system#time/history-card) · `core.history-card`

Open **Pick a moment** from the pill. Check the page title and history summary above the tools, time axis and milestone messages. Press Escape to close the legend first, then the picker. Clicking outside or focusing the page document closes a local picker. A phone sheet scrolls. A shared Follow preview is read-only.

Example states · `default`, `scale`, `side`

Source · [ScaleCard.tsx](../../packages/maxitor/maxitor-core/web/components/scale/ScaleCard.tsx) · [Scale.tsx](../../packages/maxitor/maxitor-core/web/components/scale/Scale.tsx) · [selection.ts](../../packages/maxitor/maxitor-core/web/components/scale/selection.ts) · [scale.css](../../packages/maxitor/maxitor-core/web/components/scale/scale.css) · `maxitor-core-web`

### [Mode](http://localhost:3000/design-system#time/mode) · `core.mode`

Use **One** to read a moment, **Diff** for changes on one page and **Side by side** for two views. The last label becomes **A / B** on phones. A workspace without a saved A starts at the preceding change or one day before B. Returning to **One** keeps B. An unsupported comparison falls back to **One** when history arrives.

Example states · `default`, `scale`, `side`

Source · [ScaleCard.tsx](../../packages/maxitor/maxitor-core/web/components/scale/ScaleCard.tsx) · [scale.css](../../packages/maxitor/maxitor-core/web/components/scale/scale.css) · [Frame.tsx](../../packages/maxitor/maxitor-core/web/components/frame/Frame.tsx) · `maxitor-core-web`

### [Reading the scale](http://localhost:3000/design-system#time/legend) · `core.legend`

Open **Reading the scale** and match the marks to the page’s declarations. Look for **Now** and the chosen moment, then for any bars, point kinds, sizes or flags. A comparison adds movement instructions. Desktop shows two columns. Phones show a scrolling column with touch gestures. Escape returns to the picker.

Example states · `default`, `scale`, `side`

Source · [Legend.tsx](../../packages/maxitor/maxitor-core/web/components/scale/Legend.tsx) · [legendRows.ts](../../packages/maxitor/maxitor-core/web/components/scale/legendRows.ts) · [ScaleCard.tsx](../../packages/maxitor/maxitor-core/web/components/scale/ScaleCard.tsx) · [scale.css](../../packages/maxitor/maxitor-core/web/components/scale/scale.css) · `maxitor-core-web`

### [History span](http://localhost:3000/design-system#time/time-zoom) · `core.time-zoom`

Try **7 d**, then **1 h** around a chosen publication. The selected span centers on a past moment where space allows and keeps live **Now** near the right edge. **All** follows the full history. A view panned into the past stays there as new changes arrive. The smallest span is one minute.

Example states · `default`, `scale`, `side`

Source · [ScaleCard.tsx](../../packages/maxitor/maxitor-core/web/components/scale/ScaleCard.tsx) · [geometry.ts](../../packages/maxitor/maxitor-core/web/components/scale/geometry.ts) · [scale.css](../../packages/maxitor/maxitor-core/web/components/scale/scale.css) · `maxitor-core-web`

## Selecting time

### [Time axis](http://localhost:3000/design-system#time/track) · `core.track`

Read dates and times below the track. The dashed line marks **Now** and the hatched future cannot be selected. Drag across the desktop plot to zoom into a span, use the wheel to zoom around the pointer and Shift+wheel or a horizontal gesture to pan. On a phone, tap to choose, drag the plot to pan and pinch to zoom.

Example states · `default`, `scale`, `side`

Source · [Track.tsx](../../packages/maxitor/maxitor-core/web/components/scale/Track.tsx) · [geometry.ts](../../packages/maxitor/maxitor-core/web/components/scale/geometry.ts) · [scale.css](../../packages/maxitor/maxitor-core/web/components/scale/scale.css) · `maxitor-core-web`

### [Moment and comparison handles](http://localhost:3000/design-system#time/bounds) · `core.bounds`

Move the hollow upper handle for A or the filled lower handle for B. A click inside the plot chooses the nearer bound. The top edge always selects A and the bottom edge B, even where handles overlap. They exchange roles on crossing. A track choice uses minutes, or seconds for bars shorter than a minute. Choosing the watermark’s unit returns to **Now**.

Example states · `default`, `scale`, `side`

Source · [Track.tsx](../../packages/maxitor/maxitor-core/web/components/scale/Track.tsx) · [selection.ts](../../packages/maxitor/maxitor-core/web/components/scale/selection.ts) · [Scale.tsx](../../packages/maxitor/maxitor-core/web/components/scale/Scale.tsx) · [moment.ts](../../packages/maxitor/maxitor-core/web/lib/moment.ts) · `maxitor-core-web`

### [Move interval](http://localhost:3000/design-system#time/interval) · `core.interval`

Hover over the shaded range or tab to **Move interval**. Drag the grip, or press Left or Right for one bar and Shift+Left or Shift+Right for ten. On desktop Shift+drag moves both bounds and Shift+click outside the interval centers it there. Movement stops at the limits of history. Equal bounds have no grip.

Example states · `default`, `scale`, `side`

Source · [Track.tsx](../../packages/maxitor/maxitor-core/web/components/scale/Track.tsx) · [selection.ts](../../packages/maxitor/maxitor-core/web/components/scale/selection.ts) · [scale.css](../../packages/maxitor/maxitor-core/web/components/scale/scale.css) · `maxitor-core-web`

### [Change bars](http://localhost:3000/design-system#time/history-bars) · `core.history-bars`

Read each stack upward from the axis as additions, edits and removals. A gap on a bar chart means the interval has no changes. Change the zoom and compare the reported bar width with the new grouping. Widths range from one second to seven days. The last bar stops at **Now**.

Example states · `default`, `scale`, `side`

Source · [Track.tsx](../../packages/maxitor/maxitor-core/web/components/scale/Track.tsx) · [geometry.ts](../../packages/maxitor/maxitor-core/web/components/scale/geometry.ts) · [scale.css](../../packages/maxitor/maxitor-core/web/components/scale/scale.css) · `maxitor-core-web`

### [Bar details](http://localhost:3000/design-system#time/bar-tip) · `core.bar-tip`

Hover below the milestone lane. The tip gives a moment on a plain axis or the covered interval and nonzero counts on a bar chart. Try a gap for **No changes**, then the hatched area for the future warning. Dragging or leaving the track hides the tip.

Example states · `default`, `scale`, `side`

Source · [Track.tsx](../../packages/maxitor/maxitor-core/web/components/scale/Track.tsx) · [scale.css](../../packages/maxitor/maxitor-core/web/components/scale/scale.css) · `maxitor-core-web`

## Publications and other milestones

### [Milestone point](http://localhost:3000/design-system#time/milestone) · `core.milestone`

A page declares a point’s kind, tone, look and connecting line. In the example, select the red `v4` point for **Back to v2**. A point selects its exact timestamp or moves a comparison bound. A point with a page target opens that page and preserves the chosen time. Optional flags stand above the lane.

Example states · `default`, `scale`, `side`

Source · [Point.tsx](../../packages/maxitor/maxitor-core/web/components/scale/Point.tsx) · [Track.tsx](../../packages/maxitor/maxitor-core/web/components/scale/Track.tsx) · [Scale.tsx](../../packages/maxitor/maxitor-core/web/components/scale/Scale.tsx) · [Frame.tsx](../../packages/maxitor/maxitor-core/web/components/frame/Frame.tsx) · [scale.css](../../packages/maxitor/maxitor-core/web/components/scale/scale.css) · [protocol.ts](../../packages/maxitor-panel/src/protocol.ts) · `maxitor-core-web`

### [Smaller points](http://localhost:3000/design-system#time/small-points) · `core.small-points`

The three-point button appears only when the page declares smaller points and returns at least one. In **Default**, hide the minor publication `v2` and restore it with the same button. The regular **Timeline** sample has no minor publications. An administrator can try `/w/{code}/core/panel-test/history/graph` and toggle **The smaller points** to hide or show `#44`. The selection stays put. The workspace remembers the setting locally and the catalog leaves it untouched.

Example states · `default`, `scale`, `side`

Source · [Scale.tsx](../../packages/maxitor/maxitor-core/web/components/scale/Scale.tsx) · [smallPoints.ts](../../packages/maxitor/maxitor-core/web/components/scale/smallPoints.ts) · [scale.css](../../packages/maxitor/maxitor-core/web/components/scale/scale.css) · [TestPage.tsx](../../packages/maxitor/maxitor-core/web/app/(panel)/panel-test/[code]/[[...path]]/TestPage.tsx) · `maxitor-core-web`

### [Milestone details](http://localhost:3000/design-system#time/milestone-tip) · `core.milestone-tip`

Hover over `v4` and read the rollback badge, reference, title, explanation and author. The page supplies these blocks in order. A compact title, reference and age appear while the card loads or when no card is available. A failed read gives a warning. The footer explains what selecting the point will do.

Example states · `default`, `scale`, `side`

Source · [Tip.tsx](../../packages/maxitor/maxitor-core/web/components/scale/Tip.tsx) · [Track.tsx](../../packages/maxitor/maxitor-core/web/components/scale/Track.tsx) · [Scale.tsx](../../packages/maxitor/maxitor-core/web/components/scale/Scale.tsx) · [scale.css](../../packages/maxitor/maxitor-core/web/components/scale/scale.css) · `maxitor-core-web`

### [Milestone messages](http://localhost:3000/design-system#time/milestone-summary) · `core.milestone-summary`

Look below the axis for the publication in force at each chosen time. Before the first applicable point the message reads **Nothing yet**. When the page provides a comment, it appears below the reference and title. Compare A and B side by side on desktop and as stacked messages on a phone.

Example states · `default`, `scale`, `side`

Source · [Scale.tsx](../../packages/maxitor/maxitor-core/web/components/scale/Scale.tsx) · [scale.css](../../packages/maxitor/maxitor-core/web/components/scale/scale.css) · `maxitor-core-web`

## Comparing pages

### [One or two page documents](http://localhost:3000/design-system#time/comparison) · `core.comparison`

**One** supplies a moment with no reference. **Diff** shows B against A in a single document. **Side by side** keeps A on the left and B on the right, each comparing against the other. When B is live, A uses the current watermark as its reference. In the sample compare Mina Park’s handbook instruction on both sides.

Example states · `default`, `scale`, `side`

Source · [SidePanels.tsx](../../packages/maxitor/maxitor-core/web/components/frame/SidePanels.tsx) · [frame.css](../../packages/maxitor/maxitor-core/web/components/frame/frame.css) · `maxitor-core-web`

### [Phone panel switch](http://localhost:3000/design-system#time/phone-side) · `core.phone-side`

At 520 px and below, **Side by side** starts with B visible. Use the **A** and **B** buttons in the panel head. The hidden document stays mounted so it keeps its position. With **Track** on, switching sides brings the last selected item into view.

Example states · `default`, `scale`, `side`

Source · [SidePanels.tsx](../../packages/maxitor/maxitor-core/web/components/frame/SidePanels.tsx) · [frame.css](../../packages/maxitor/maxitor-core/web/components/frame/frame.css) · `maxitor-core-web`

### [Track the same item](http://localhost:3000/design-system#time/track-selection) · `core.track-selection`

Use stable anchors for corresponding items. With **Track** on, hover over Mina Park’s card to mark its counterpart, then select it to bring the match into view. Turn **Track** off in the B header to inspect each page independently. On a phone, switch to B to reach this control.

Example states · `default`, `scale`, `side`

Source · [SidePanels.tsx](../../packages/maxitor/maxitor-core/web/components/frame/SidePanels.tsx) · [frame.css](../../packages/maxitor/maxitor-core/web/components/frame/frame.css) · [useAnchors.ts](../../packages/maxitor-panel/src/canvas/useAnchors.ts) · `maxitor-core-web`

### [Tracking feedback](http://localhost:3000/design-system#time/tracking-note) · `core.tracking-note`

With **Track** on, point at Sam Rivera’s added card in B. A reports **Not in A**. A page may instead report a filtered match or name the parent it can show. A match already in view needs no message. **Brought to the centre** clears after 2.5 seconds.

Example states · `default`, `scale`, `side`

Source · [SidePanels.tsx](../../packages/maxitor/maxitor-core/web/components/frame/SidePanels.tsx) · [notes.ts](../../packages/maxitor/maxitor-core/web/lib/notes.ts) · [frame.css](../../packages/maxitor/maxitor-core/web/components/frame/frame.css) · `maxitor-core-web`
