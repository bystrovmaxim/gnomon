# Design system verification

## Phase 1 · Production inventory

On 2026-12-30 the branch `feature/issue-123-maxitor-design-system` matched `main` at `60ccff39660289c18f17c0bf681fe2dcdc3e1822`. The [analysis](tasks.md#acceptance-coverage) covered 14 requirements and six success criteria, with no critical findings left. All 16 checklist items passed. There are no approvals for new designs in this inventory.

| Reference | Observed version or setting |
| --- | --- |
| Runtime | Node 22.23.1, npm 11.11.1, Python 3.12.4, uv 0.10.11, AOA `5036ae06` |
| Application | Maxitor 4.28.0, core web 1.26.0, Next.js 16.4.6, Events 1.5.0, Notes 0.23.0 |
| Shared controls | Tokens 0.6.0, panel 0.20.0, graph viewer 1.0.7 |
| Browser | Playwright 1.64.1 with Chromium 156.0.8078.4. Desktop 1360 × 840 and phone 375 × 812 CSS pixels, 100% zoom |
| Core | Fresh [events stand](quickstart.md#start-a-fresh-notes-stand) at `localhost:3123`, API port 8123, isolated PostgreSQL 16.14 on port 55523, local mail outbox. GET / and the sign-in options both returned HTTP 200. |
| Viewer | Vite development on 5123 and built preview on 5125, local graph on 5124 and viewer API on 8000. Its own `/examples/model/graph-json` returned HTTP 200. |

Prepared the pinned submodule, ran `uv sync --frozen --all-extras --all-packages` and installed locked web and viewer dependencies with `npm ci`. Read the web instructions and installed Next.js layout and CSS guides. Use a disposable account, organization and Notes items. Use the same input, focus, selected filters, mode and viewport when comparing examples. Record observed behavior separately from source-only candidates. The full catalog comparison and the independent post-push browser run belong to later phases.

### Notes scenario inventory

Opened all 36 named screens from [SCREENS](../084-notes-draft-published/mockup/index.html#L6310) using `#<id>-bare` and `#<id>-phone-bare`. Both sizes apply to the first 30 screens. The six cases in group 5 explicitly set phone mode, so a separate desktop run does not apply to them. Inspected 66 rendered pairs including the Maxitor frame and its nested Notes frame. All contained a canvas and 18 contained an open dialog. Direct loads raised no page exceptions. The interaction checks below uncovered errors after load. The annotations include `1.9`, but it is not a named screen. Exercise publishing an empty draft from 1.8 separately.

The following table maps the historical examples to production code. [Draft](../../packages/maxitor-plugin-template/web/app/%5Borg%5D/items/%5Bitem_id%5D/DraftView.tsx) opens at the item path. [Published](../../packages/maxitor-plugin-template/web/app/%5Borg%5D/items/%5Bitem_id%5D/published/PublishedView.tsx) adds `/published`. Both use [PanelPage](../../packages/maxitor-panel/src/PanelPage.tsx), the [history declarations](../../packages/maxitor-plugin-template/web/app/%5Borg%5D/notes/history.ts) and the [comparison model](../../packages/maxitor-plugin-template/web/app/%5Borg%5D/notes/compare.ts). Each row is a target for T032 and T036. Only the observations below the table have been compared with the live application so far.

| Screen | Fixture and interaction | Production surface to compare |
| --- | --- | --- |
| 1.1 | Anna’s five changes on v6 | Draft cards, counts, State disks and text marks |
| 1.2 | Hide new and changed | Draft State filter and the remaining deletion |
| 1.3 | Revert m1, then choose only New | Draft unavailable sign and filtered empty state |
| 1.4 | Compose a note | Draft New note dialog, focus, Write and Cancel |
| 1.5 | Change p1 again | Draft inline editor, Save and Cancel |
| 1.6 | Revert p2 | Draft confirmation, Keep and Give up |
| 1.7 | Olga publishes first | Draft warning and per-note conflicts |
| 1.8 | No private changes | Draft empty message and Publish behavior |
| 2.1 | Open v6 | Published revision card, author and date filters |
| 2.2 | Select Olga alone | Published Authors rows and resulting cards |
| 2.3 | Edit Olga’s p3 | Published edit link opens Draft editor |
| 2.4 | Delete p6 in the draft | Published pending deletion and route back |
| 3.1 | Open publication on v6 | Draft [revision dialog](../../packages/maxitor-plugin-template/web/app/%5Borg%5D/notes/RevisionDialog.tsx), metadata and summary |
| 3.2 | Publish Anna’s changes directly | Published v7 and confirmation |
| 3.3 | Start again from v6, publish Olga’s v7 first | Draft conflict dialog for p2, p4 and p5 |
| 3.4 | Keep Anna’s p2 and p4, concede p5 | Draft conflict choices and submission readiness |
| 3.5 | Publish resolved draft | Published v8, four accepted changes, one abandoned |
| 4.1 | Open Published history | Scale, revision points and current detail |
| 4.1a | Open Draft history | Scale, private edits and published milestones |
| 4.2 | Between the second and third draft edits | Draft read-only view with two changes |
| 4.3 | After p6 is drafted and before v6 | Published v5 at the selected time |
| 4.4 | Same instant as 4.3 | Draft of p6 before it becomes v6 |
| 4.5 | Compare v6 with Olga’s v7 | Published Diff, change marks and stepper |
| 4.6 | Open the change list | Published stepper popover or sheet |
| 4.7 | Choose the second change | Published selection, camera and detail |
| 4.8 | Switch to Side by side | Two Published regions and the phone A/B selection |
| 4.9 | Select the 4.2 instant as A and Now as B | Draft range, comparison counts and scale |
| 4.10 | Close the picker | Draft comparison, actions and stepper placement |
| 4.11 | Choose a draft change | Draft selection, focus and camera |
| 4.12 | Open the stepper list | Draft popover or sheet, dismissal and focus return |
| 5.1 | Phone draft | Compact frame, filters, toolbar and actions |
| 5.2 | Open p2 tools | Draft action sheet, Edit and Revert |
| 5.3 | Decide only p2 | Partial conflict choices in the publication sheet |
| 5.4 | Phone Published | Revision, card tools and filters |
| 5.5 | Open Draft filters | Filter sheet, status signs and Done |
| 5.6 | Open the tree | Core drawer, item, selected page and dismissal |

Follow both [navigation paths](../084-notes-draft-published/mockup/index.html#L6398) in addition to the direct links. The conflict path runs 1.1 → 1.7 → 3.3 → 3.4 → 3.5. The edit path runs 2.1 → 2.3 → 3.1 → 3.2. Use independent items for the two outcomes. During the live replay preserve each change through the transitions. The mockup’s direct links reset the sample data at each stop. The [comparison procedure](quickstart.md#3-reproduce-and-correct-discrepancies) maps historical times to actual revision boundaries.

### Inventory and source agreement

The [core](../../packages/maxitor/maxitor-core/web/components/design-system/catalog/core.json), [panel and tokens](../../packages/maxitor/maxitor-core/web/components/design-system/catalog/panel.json) and [diagrams](../../packages/maxitor/maxitor-core/web/components/design-system/catalog/diagrams.json) files hold the authoritative inventory. Published the [inventory](https://github.com/bystrovmaxim/gnomon/issues/123#phase-1-inventory) and [confirmed differences](https://github.com/bystrovmaxim/gnomon/issues/123#confirmed-differences) in #123. Count each entry in its primary group. References connect shared controls, host placements and related implementations.

| Group | Core | Panel and tokens | Diagrams | Total |
| --- | ---: | ---: | ---: | ---: |
| Foundations | 0 | 18 | 0 | 18 |
| Frame | 23 | 0 | 0 | 23 |
| Time | 21 | 0 | 0 | 21 |
| Page controls | 0 | 23 | 28 | 51 |
| Content | 0 | 14 | 25 | 39 |
| Placement | 4 | 3 | 7 | 14 |
| **Total** | **48** | **58** | **60** | **166** |

- Checked 166 distinct IDs and owner/name pairs, 78 references, family membership, source paths and symbol text. All references resolve without cycles. The entries cite 906 distinct file and symbol pairs in 191 files.
- A temporary check rejected four independent mutations in memory. It caught a duplicate ID, a dangling reference, a self-reference and a second export binding for `RangeFilter`. The unmodified inventory passed. T014 and T019 cover the permanent catalog checks.
- Matched all 213 CSS token names to exactly one definition. Compared public TypeScript entry points with the inventory. Of 232 exported names across package paths, 61 support visible entries and 171 have documented exclusions. [RangeFilter](../../packages/maxitor-panel/src/shell/types.ts#L53) belongs to `panel.filters` once. The two interactive examples use [Numbers and Dates](../../packages/maxitor-panel/src/shell/Filters.tsx).
- The core positions the panel's stepper. The standalone viewer has its own `ChangeStepper` beside the version control. The inventory links these two implementations and the two `DiffCard` implementations. It distinguishes 34 diagram entries used in both hosts, 25 for the viewer alone and one panel adapter.
- Both [icon checks](quickstart.md#1-inventory-and-source-agreement) passed in read-only mode. The [viewer build](../../packages/maxitor/maxitor-web/client/vite.config.ts#L34) ran the release check against the [1.0.7 pin](../../packages/maxitor/maxitor-web/client/renderer.lock.json) and passed. No generated assets changed.

### Running reference

Installed Notes through Marketplace in a disposable organization. Verified the [installed release and frontend](quickstart.md#3-reproduce-and-correct-discrepancies) against the checkout. The wheel SHA-256 was `41c6b939bad52f9843d00862896ae49c32a175b929ce1c40113191dfa0be8d52`. The running image matched the frontend image `sha256:e2daff2e9cf3f79a1e63bf9f09ee066d95ce522eda39ab15ad537971d4bb4cd9`.

With the test tab bound, `POST /p/notes/api/inventory123/items` with `{"title":"Payments"}` returned an item ID and a change time. Published one note as v1, then added four draft notes. Compared Now with the instant after the first draft note. The stepper showed three changes. Turning off New hid all four notes and Back restored them. The steps below use this sample to check the controls. The two full publication histories remain part of T032.

### Confirmed differences

Desktop and phone refer to the viewports in the version table. These observations apply to the pinned baseline. Corrections, approval of changed designs and the corresponding regression results belong to phase 3.

| Entry and scenario | Expected result | Observed result and reproduction | Owner and scope |
| --- | --- | --- | --- |
| `panel.actions`, `panel.stepper` · Draft 4.9–4.12 · desktop and phone | The stepper takes the actions' place during comparison. | [The mockup](../084-notes-draft-published/mockup/index.html#L5175) still offers New note and Publish alongside the stepper. In live Draft, open `?mode=diff&from=<first draft time>`. [PanelPage](../../packages/maxitor-panel/src/PanelPage.tsx#L151) shows only the stepper. Its list opens as a popover or a phone sheet. Returning to Now restores both actions. | Notes mockup · T036 and T040. Keep production behavior. |
| `panel.filters`, `panel.date-filter`, `panel.status` · Published 2.1, 2.2, 4.5–4.8 and phone 5.4 · both applicable sizes | Offer Authors, Written and Last change. Offer Changes in comparison. | [The mockup](../084-notes-draft-published/mockup/index.html#L5147) builds only Authors. [PublishedView](../../packages/maxitor-plugin-template/web/app/%5Borg%5D/items/%5Bitem_id%5D/published/PublishedView.tsx#L157) shows the two date ranges and the comparison filter. On desktop either `written=..2000-01-01` or `changed=..2000-01-01` hid the one note. Clearing the range restored it. | Notes mockup · T036 and T040. Keep production behavior. |
| `panel.filters`, `panel.dialog`, `panel.card` · phone 1.1, 4.5, 5.4 and both sizes 1.4, 1.5, 3.1 | Open Filters by tapping its button. Retain the entered text in New note, Edit and the publication title. | The [mockup state](../084-notes-draft-published/mockup/index.html#L5003) is a lexical binding. The nested handlers read or write `top.S`, which is undefined. Tapping [Filters](../084-notes-draft-published/mockup/index.html#L5158) throws on `fopen` and keeps the sheet closed, although loading 5.5 directly works. Typing throws on [compose](../084-notes-draft-published/mockup/index.html#L5274), [editText](../084-notes-draft-published/mockup/index.html#L5191) and [title](../084-notes-draft-published/mockup/index.html#L5293). Live Notes opens the phone sheet and retains “Inventory sample” in all three fields after blur with no exceptions. | Notes mockup · T036 and T040. Test the actual gestures and data flow as well as direct loads. |
| `panel.status`, `core.panel-test` · drawing in Diff · desktop and phone | Changes keeps +, ~, − and = visible even when a category is absent. | Open `/w/<org>/core/panel-test/drawing?mode=diff&from=2000-01-01T00:00:00Z` and expand Changes. [TestPage](../../packages/maxitor/maxitor-core/web/app/%28panel%29/panel-test/%5Bcode%5D/%5B%5B...path%5D%5D/TestPage.tsx#L120) removes the absent rows, leaving Added and Removed. Published Diff with the same query retains all four signs. | Core panel test page · T033 and T038. The shared signs already render correctly. |
| `panel.canvas`, `core.panel-background` · Notes Draft · desktop | A single visible field of dots moves and scales with the camera. | Pan by 83 and 111 CSS pixels. The scene translation moved from (192, 140.358) to (109, 29.358). Zoom changed scale from 1.01032 to 1.21239. The [canvas background](../../packages/maxitor-panel/src/canvas/canvas.css#L3) kept position `0% 0%` and size `20px 20px` through both actions. | Panel canvas · T034 and T039. Check the other surfaces independently before changing the [frame fallback](../../packages/maxitor/maxitor-core/web/components/frame/frame.css#L82). |

### Diagram checks and limits

To reproduce the built viewer results, start the [viewer API](../../packages/maxitor/maxitor-web/README.md#backend) on port 8000. In a separate terminal serve only a temporary copy of the input graph.

```sh
sample=$(mktemp -d)
cp packages/maxitor/maxitor-web/graph.json "$sample/viewer.json"
python3 -m http.server 5124 --bind 127.0.0.1 --directory "$sample"
```

In another terminal run the following and open the [map](http://127.0.0.1:5125/?source=http%3A%2F%2F127.0.0.1%3A5124%2Fviewer.json&view=full-graph). The build includes the release check. When using this procedure, omit the separate pin command.

```sh
cd packages/maxitor/maxitor-web/client
npm ci
npm run build
npm run preview -- --host 127.0.0.1 --port 5125 --strictPort
```

- Loaded the local Maxitor graph in the built viewer on port 5125. Map, OrganizationDomain ERD, use cases, the InvitationCoreEntity lifecycle and events rendered on desktop and phone. In the desktop map, hiding Entity while EntityField was enabled exposed “What hides EntityField”. Hover showed “EntityField is hidden”. Choosing Show Entity cleared the indicator. The [panel adapter](../../packages/gnomon-graph-viewer/src/panel/tools.tsx#L39) forwards labels, absent flags and icons. Its filter rows omit this reveal action. This host difference is recorded in `diagram.hidden-mark`.
- **Development server limitation** · In Vite development mode on port 5123, OrganizationDomain ERD reported “Layout worker failed”. The [worker request](../../packages/gnomon-graph-viewer/src/lib/erdLayoutClient.ts#L26) resolved under `/node_modules/.vite/erd/` and returned the HTML entry page with HTTP 200 instead of a worker module. The built viewer loaded the layout. Use the built preview for this comparison. The development server behavior belongs to the viewer build configuration.
- On both sizes the top row measured 44 CSS pixels without horizontal overflow in Published and the test drawing. The opaque canvas covered the frame background. No doubled grid or CSS collision was observed in these samples. T034 and T035 cover the remaining surfaces, context changes and computed styles. Before joining an organization the account path has no avatar menu. T029 covers that entry point.

## Phase 2 · Live catalog

### Revision checks and reuse

On 2026-12-30 all 11 tests in `node --test tests/scripts/design-system-revision.test.mjs` passed on Node 22.23.1. In 18 separate broken copies each change failed its intended test alone. The tests cover independence of state and size pairs, shared inputs, running inputs, declaration order and separate component test evidence. The [scope](design.json) and preview use the same [scenario definitions](mockup/scenarios.json). The three inventory files moved unchanged into the [catalog](../../packages/maxitor/maxitor-core/web/components/design-system/catalog/) and the issue now points there.

No new shared component was necessary for the proposed layout. The following entries cover it.

| Surface | Reuse |
| --- | --- |
| Catalog header, sidebar, phone drawer, lookup and reset | `core.top-row`, `core.path`, `core.tree`, `core.tree-marks`, `panel.button` and the existing search and layout styles |
| Opening the catalog before and after organization selection | `core.avatar`, `core.chooser`, `core.registration` and `core.organization` |
| Foundations and examples | Production token sets, `panel.page`, `panel.canvas`, existing filters, cards, dialogs, sheets and marks |
| Time and history | `core.moment`, `core.scale` and `core.phone-side` with local sample selections |
| Diagram examples | `diagram.panel` for the five families and the viewer controls for viewer-only interactions |

### Interactive preview

Install the locked dependencies with `npm ci` in the core web, viewer client and Notes template web directories. From the repository root run `node specs/097-maxitor-design-system/mockup/build.mjs` and open [Preview](http://127.0.0.1:41523/?scenario=palette&size=desktop). The build uses a temporary directory, loopback and the bundled worker. Select a scenario and size in the top bar. The inner document uses local fixtures. The panel and frame have separate documents so their card classes stay scoped.

In Chromium, opened all 33 scenarios including the nested frames and dialogs. The phone drawer has only one size, giving 32 desktop and 33 phone cases. Fixed a phone overlay on desktop search and increased the available space for date actions. The final pass had no page or console errors, HTTP failures, requests outside the preview or application API calls. The intentional load failure showed the retry control on both sizes.

For member, administrator, many organizations, chooser and registration, checked Escape, keyboard reopening, following the link, empty lookup, clearing it, finding `ChoiceFilter`, expanding, closing and resetting on both sizes. Clearing the sample filter restored ten cards. Checked the five drawing families, an older and newer version, comparison, zoom, fit and local room controls. The map filter initially repeated a deferred selection. The preview keeps its filter slot stable until the rows change. Recheck this interaction in the production binding.

All 166 catalog entry links opened their own default examples at 1360 × 840 and 375 × 812. Across 332 visits the requested IDs and rendered frame addresses agreed. There were no page exceptions, HTTP requests to outside hosts or application APIs, or horizontal document overflow. This checks initial loads. It does not certify every interaction in the delivered catalog.

The production [frame](../../packages/maxitor/maxitor-core/web/components/frame/Frame.tsx#L387) owns the time scale, tree and account header. For example, [Notes](../../packages/maxitor-plugin-template/web/app/%5Borg%5D/items/%5Bitem_id%5D/DraftView.tsx#L268) gives `PanelPage` the State filter rows and actions. Its page uses the shared panel package. The preview composes sample account and tree markup with the existing styles and marks. T023 and T029 must reuse production presentation with local callbacks in the running catalog.

Follow up at matching widths during the comparison. On a phone the viewer Events mode selector partly covers Show filter. In the 341 × 487 panel it partly covers the top port until zooming out. In a narrow sample room the version label shrinks beside participants and the Open room label is clipped in Diff. The lifecycle pair has no changes. With WebGL disabled the ERD fallback opened 34 tables. Switching Added off and on in the sample map comparison changed 923 to 128 and back to 923.

### Inventory and preference checks

On 2026-12-30 the maintainer approved the 65 mockup pairs in [the specification](spec.md#previous-mockup-review). The test-first inventory run failed on the missing catalog module. On Node 22 the four tests in `design-system-index.test.ts` passed against the typed inventory, including 414 source references, both widths and the viewer-only reveal action. Separate temporary changes broke search, empty-variant validation, phone coverage and the viewer-map state. Each failed only its own test. The negative data cases exercise duplicate owners, invalid sources, dangling references and cycles.

The scale's workspace default still reads and writes `maxitor.scale.hide-small`. A temporary copy with an unconditional preference read failed the isolated preference test. The unchanged branch test passed. Both personal-card tests passed, including a workspace that remembers the preference and a sample that leaves the browser store untouched. Before the panel change only the sample test failed.

### Canvas revision and frame controls

The maintainer requested a canvas for all content and approved the revised [65 preview pairs](spec.md#phase-2-review-history) before the corresponding production edits. The previous decision is retained in [the review history](spec.md#previous-mockup-review). The catalog delegates content to `PanelPage` and `MaxitorCanvas`. Filters, page actions, dialogs and the frame stay in screen coordinates. The diagram surfaces retain their own production cameras. The previous document toggle was removed.

The refreshed preview opened all 65 pairs without a page error. All 58 panel and foundation entries on both sizes had one canvas and one zoom bar. Zoom in changed the transform in 116 of 116 trials. On the old build the new [canvas check](../../packages/maxitor/maxitor-core/web/scripts/design-system-canvas.mjs) failed on the first token page. On the updated production build 65 examples passed at both sizes, including colored tokens, empty filters and long tables. A zoom changed the content width and left the toolbar fixed. The 18 foundation pages passed 426 keyboard selections. The palette also survived a hidden frame becoming visible, resize, Fit, drag, wheel and touch.

The workspace header, presence list, Follow button and confirmations, camera return, notification stack, organization choices, invitation form and sign-in options share production presentation. Only the sample supplies local callbacks. On both sizes the sample changed the selected person and organization, stopped or kept following, dismissed notifications and closed the account forms without a live call. Four isolated account checks passed. Five deliberate changes to the account, invitation, sign-in or navigation path failed only the corresponding check. The production paths matched the original behavior in 16 isolated comparisons. The browser checks complement these temporary comparisons.

For the real tree, loading, empty, retry, paging, a selected row, the timeline and comparison were tried at both sizes. Retry showed 50 reviews, More added two, the previous moment left three and returning showed 50. Both tree tests passed. Replacing the local list with the usual API path failed only the isolation test. The provider had already claimed Shift and an arrow. Handling the shared key predicates in the local scale restored the same transition from the tree on desktop and phone without intercepting text entry.

### Production build and isolation

Node 22 type checks, the production build and token checks passed. Intentional token violations in each new checked root were rejected. The index has 166 entries and 418 source references after extracting the shared presence controls. The five proxy tests passed. Five isolated mutations each failed the intended test. The sample tests covered validation, reset, protocol events, cancellation, denial and retry. A wrong owner failed the local navigation check. An intentional change to the generated map sample failed the derivation check.

With the API stopped, Chromium visited all 933 registered state and size pairs in the first production build. With the new canvas revision it rechecked the 527 affected pairs. All 406 drawing pairs used the same renderer. No catalog page requested application data. The guest could clear all filters, open a real personal card, reset, reload and return to the catalog. Unknown fragments returned to the palette. The previous layout of the calendar and other fixed panels made their document body zero-height. The browser check now waits for the visible canvas content.

The full access journey passed on the local production build with the isolated API at port 8124 for both sizes. It covered a guest, registration, pending invitation, organization chooser, member, administrator, a long organization menu and a session due for renewal. The panel filter and the host time selection exercised client transitions. Only the protected positive control renewed the session. A separate test with an immediately issued registration token returned HTTP 401 with `password_changed`. The password timestamp has finer precision than the token issue time. The positive control now signs in again after setup to get an eligible session. The account and renewal implementation is unchanged.

All seven diagram journeys passed, including all five drawing families, HiddenMark and WebGL fallback. The cold-load check saw no fixture or worker at sign-in, in the workspace or on the initial palette. Selecting ERD loaded both, and leaving destroyed the worker and the frame. The same cold-load check passed after the palette moved onto the canvas. The renderer suite passed 28 tests, the library version suite passed 52 and the standalone room suite passed 22. Before the map fix the controlled panel update triggered 52 callbacks for one change. The viewer now keeps the current rows in the panel update path. Renderer 1.0.8 is pinned by core web and both demonstration plugins. Version 1.0.9 is the compatibility fixture only.

### Stand and running acceptance

The fresh events stand on localhost:3123 passed `check-core.mjs --design-system` on 2026-12-30. It checked the guest, registration, chooser, administrator and member routes, 65 canvas examples at both sizes and seven drawing journeys. The full catalog walk on this development server covered 933 distinct state and viewport pairs. During compilation, 17 examples initially exceeded the short readiness window or had an empty body at the deadline. All 17 passed in isolation with a longer readiness wait. No application request, session mutation or room connection came from a live example. The 166 entries and 418 references are unchanged. The maintainer separately accepted the running catalog and menu for the 65 specified pairs in chat. See [Design approval](spec.md#phase-2-review-history).

The Marketplace installed Notes 0.23.0 on Maxitor Core 4.28.0 in `notes123-review-1230-v2`. One deployed build used schema `notes_0_23_0`, wheel SHA-256 `41c6b939bad52f9843d00862896ae49c32a175b929ce1c40113191dfa0be8d52` and frontend image `sha256:ef346545a11a91b2fdd469e6ac06af9e5cb3862f52c745c1d87fc0df99168c1f`. Both source comparisons were clean and the running container used that image.

At 1360 × 840 and 375 × 812, compare Published with [ChoiceFilter](http://localhost:3123/design-system#page-controls/choice-filter) in equal 1105 × 796 and 375 × 768 viewports. The filter widths were 148 and 375 px. Rows were 126 × 22 and 343 × 22 px, with 20 × 20 initials and a disabled opacity of 0.42. The sample colors follow the person key. The expanded example frame has a one-pixel border on each side.

Carry the following findings into the live comparisons in phase 3.

- Clearing the sole author, Mina Park, on Published kept one card visible on both sizes. The catalog suppressed the last selection and Clear filters restored ten cards. Check the empty selection in the Notes page.
- After tapping Done in the phone filter sheet, neither page returned focus to Filters. Check dismissal in the shared panel.
- Inspect the Now label in the presence example with four participants at a 341 px inner width. Compare it with the frame at full width before deciding the owner.

## Phase 3 · Reconcile the catalog and running pages

### Matched histories and controls

The baseline is `ac90ef2d6f58ae0e1e2c9727ed81ab9d987fbe2c`, immediately after the phase 2 acceptance. The disposable Notes installation used the build verified above. Three independent browser sessions represented Anna, Ilya and Olga. The two histories were recreated before comparing the screens. `MAXITOR_DESIGN_EVIDENCE` retains each run's server IDs, source IDs, operations and exact timestamps locally. The following times are UTC on 2026-12-30.

| Sample point | Direct history | Competing history |
| --- | --- | --- |
| v1 | 11:17:49.142023 | 11:17:52.431710 |
| v2 | 11:17:49.571701 | 11:17:52.762954 |
| v3 | 11:17:50.185069 | 11:17:53.143261 |
| v4 | 11:17:50.715931 | 11:17:53.508441 |
| v5 | 11:17:51.213890 | 11:17:53.945564 |
| 4.3–4.4 after the private change to p6 | 11:17:51.399000 | 11:17:54.125000 |
| v6 | 11:17:51.453744 | 11:17:54.186943 |
| 4.2 and 4.9–4.12 after the second of five draft edits | 11:17:51.761000 | 11:17:54.571000 |
| Last draft edit | 11:17:51.939825 | 11:17:54.781230 |
| v7 | Anna at 11:17:55.008608 | Olga at 11:17:55.557046 |
| v8 | Inapplicable, Anna published without conflict | Anna at 11:17:56.016402 |

Anna's publication after Olga's returned HTTP 409 with conflicts on p2, p4 and p5. Anna kept her p2 and p4 and gave up p5. Published v8 matched those decisions. Ilya could not see Anna's private changes. Fresh items kept destructive cases independent. Both the [standalone example](../084-notes-draft-published/mockup/index.html) and the [installed plugin](../../packages/maxitor/maxitor-core/web/scripts/design-system-notes.mjs) were inspected on the 66 applicable pairs in the [scenario inventory](#notes-scenario-inventory). The [comparison table](notes-scenarios.json) records the expected controls, counts and revisions. The six phone-only screens have no desktop equivalent. A guest reached the sign-in page and a controlled HTTP 503 offered Try again, which recovered the real page. A long note remained intact through keyboard resizing and editing.

### Findings before corrections

| Owner and entry | Reproduction and observation | Required result and regression |
| --- | --- | --- |
| Notes example · `core.tree-marks`, `panel.stepper`, `panel.status` | On both sizes the nested frame used its private tree marks despite matching icons in the unused icon set. 4.9–4.12 also showed editing actions. 4.8 drew both versions in one scene, including on the phone. The stepper read an undefined copy of the page state. | Render the generated marks in the frame and give comparisons their own change control. Separate the two sides, with an A/B switch on the phone. Exercise the list and both directions, including Escape. |
| Notes example · `panel.choice-filter`, `panel.date-filter`, `panel.dialog` | The earlier phone and input failures reproduced. 1.8 disabled Publish, while the actual empty draft accepts the metadata and keeps the refusal in the open dialog. Published lacked both dates and 4.5–4.8 lacked Changes. | Keep typed values through redraw and test both publication outcomes. Match the available sections, orders and unavailable choices. |
| Notes · `panel.status` and `panel.choice-filter` | In 1.1, 2.1 and 4.5 an explicit empty State, Authors or Changes parameter left all cards visible at both sizes. 1.3 correctly kept New after Revert and restored four cards after clearing the filter. | An omitted parameter shows all. An empty parameter shows none. Reproduce the 1.3 sequence in the catalog's draft example. |
| Notes · `panel.stepper` | On both sizes 4.12 showed internal state prefixes inside the change title, such as `changed\u007cChargebacks`. | Compare state and text separately. Keep the title readable and preserve a literal vertical bar typed by the author. |
| Shared panel and frame · `panel.filters`, `panel.stepper`, `panel.date`, `core.drawer`, `core.presence` | Done, Escape and choosing a step or date could strand focus on the document body. Escape left the phone drawer open. With four participants, Now had 6 of 27 px at 341 px and no space at 320 px. | Return focus to the opener unless the user picked a new focus target. Check the real drawer and the narrowed catalog frame. |
| Shared styles and `core.panel-test` | At both sizes, the catalog header inherited 13 px instead of 16 px. Zoom inherited the browser font outside a workspace. Drawing Diff omitted Changed and Unchanged. | Match the frame and toolbar styles and show all four signs. A missing sign and a changed SVG path independently failed the live check and passed after restoration. |
| `panel.canvas`, ERD, use cases, events, lifecycle and map | At both sizes the first five surfaces kept a 20 px stationary field. The map moved by a different distance than the scene and kept a 22 px pitch on zoom. | At Fit keep the original density. Move and scale one field with its camera. Preserve the adjacent panel, frame and fallback. Deliberately doubled and stationary fields failed the check. |

### Corrections and regression checks

The maintainer approved the interactive catalog, account surfaces and Notes in chat on 2026-12-30 before the production edits. The preview opened 69 catalog and account pairs with no errors and 66 Notes pairs. The drawer only exists on a phone. Notes 5.1–5.6 describe the phone versions of Draft, its item commands, conflicts, Published, the filter sheet and the tree. Desktop uses the corresponding earlier screens, so those six extra phone layouts have no desktop pair. All other screens have both sizes.

- [Status and tree synchronization](../../scripts/sync-status-disks.mjs) and [tree marks](../../scripts/sync-mockup-icons.mjs) passed in check mode. Eight focused tests passed. Replacing the minus sign in a disposable copy made the checker reject the choice block. Its write mode restored the exact approved file. Changing a live absent sign and then its SVG path in separate trials caused the expected failures. [The test drawing](../../packages/maxitor/maxitor-core/web/app/%28panel%29/panel-test/%5Bcode%5D/%5B%5B...path%5D%5D/TestPage.tsx) now uses the same four change choices as the shared filter.
- [The historical example](../084-notes-draft-published/mockup/index.html) now uses the generated tree icons in the visible frame, an independent A and B in 4.8, the phone side switch and the comparison stepper in place of editing actions. Both directions and the list work. Typed note and publication values survive redraw. The date inputs in this HTML file exercise the same filter ranges as the installed calendar. The [browser walk](../../packages/maxitor/maxitor-core/web/scripts/design-system-notes-mockup.mjs) verified all 66 pairs, including the refused empty publication.
- [Placement and focus](../../packages/maxitor/maxitor-core/web/scripts/design-system-placement.mjs) passed on both sizes after 8 desktop and 16 phone differences in the baseline. The header uses 16 px and the toolbar uses the shared font. Escape closes the drawer. The list, calendar and filter sheet return focus to their openers while clicks into another field preserve that new target. Four participants leave the Now label readable. The focused panel tests passed 65 of 65. The isolated calendar checks covered 32 interactions and the placement checks caught three deliberate changes.
- [The pixel check](../../packages/maxitor/maxitor-core/web/scripts/design-system-backgrounds.mjs) passed for the panel and all five diagram types at both sizes. On desktop the repeat interval changed from 20 to 16.67 px on the panel, 22 to 14.76 px on the map and 20 to 16 px for each SVG drawing. The neighboring scene and fixed controls stayed put. The frame fallback remained visible off canvas. The general canvas check covered 65 examples at both sizes.
- The [shared renderer](../../packages/gnomon-graph-viewer/release.json) is 1.0.9 and the comparison fixture is 1.0.10. All four consumer pins matched. Renderer tests passed 42 of 42, viewer tests 51 of 51 and release tests 52 of 52. The clean viewer build passed 14 Chromium journeys, including a 375 px phone, two graphs, split ERD, events and map. Ten version B links survived reload and no page error was observed. Both demonstration wheels reproduced on a second build. Their existing 1.0.6 version had only been used on disposable stands.
- [Draft and comparison](../../packages/maxitor-plugin-template/web/app/%5Borg%5D/notes/draft.ts) passed 15 tests, including the two that failed before the change. Explicitly clearing the selection produces no rows. A missing parameter still shows all rows. Titles preserve literal vertical bars and omit the internal state prefix. Three independent changes to the filtering and label logic each failed just their intended test. The core web, installed panel copy, Notes and renderer passed their type checks.

### Installed build and follow-up checks

The full [design-system journey](../../packages/maxitor/maxitor-core/web/scripts/check-core.mjs) completed on 2026-12-30 with a fresh events profile. The marketplace performed the first deployment of Notes 0.23.1 in a new organization. The installed frontend matched the reviewed Notes app byte for byte and the builder copy matched the panel sources. Wheel SHA-256 `d898d57df1f4ddfd87e8ab4e6eaf9d9b5f3104169414174506731d2ce8e0c8c1`, Maxitor 4.28.0 and container image `sha256:97d0d40e6b60cb442908d2db3fd700052634db98e4f52b4e16fc1691438e27b5` matched the deployment record. The gateway returned 502 during initial startup. The readiness check waited for the backend and frontend before recording results.

The [installed Notes check](../../packages/maxitor/maxitor-core/web/scripts/design-system-notes.mjs) replayed both histories in separate sessions for Anna, Ilya and Olga. All 66 expected pairs passed. They include the two halves of 4.8, the phone switch, both orders of publication, three conflicts, v8, private drafts, empty filters and a controlled failure followed by a successful retry. With only New selected in 1.3, both the catalog and installed page showed the empty state and restored four cards on clearing. A guest received HTTP 401 on a direct read.

The guide review exposed two stale symbol references (`orgItems` and `SMALL_KEY`) and obsolete claims about the avatar and test drawing. [The inventory check](../../packages/maxitor/maxitor-core/web/tests/design-system-index.test.ts) failed on a missing symbol while the other three tests passed. It now resolves each source symbol and passes all four tests. The account menu points to the shared header and is present on both /w and /new. Rebuilding the diagram previews with 1.0.9 gave byte-identical HTML and assets to the earlier preview.

The first sample for `core.small-points` had no eligible milestones. The comparison arrows moved only B, shortening the interval. Both new browser assertions failed at each viewport. After separate approval of the [revised mockup](mockup/scenarios.json), the default example supplies a minor v2. The regular timeline keeps the original publications. Hiding and restoring v2 leaves the workspace preference untouched. Moving back changes 14–30 April to 12–28 April. Shift+Right restores the original interval. All four checks then passed. The two added viewports bring the catalog and menu to 71 pairs. The 36 updated catalog and account pairs passed the follow-up preview walk. A missing import in the selection test harness was repaired using the actual preference module in sample mode. The 37 affected time tests and web type check passed.

The maintainer accepted the running catalog, account surfaces and installed Notes in chat on 2026-12-30 after the updated mockup approval. Recomputed all 137 [screen decisions and 137 running decisions](spec.md#phase-3-final-review-history) from the reviewed inputs. All 66 captured Notes views were available side by side for desktop and phone where applicable.

## Phase 4 · Rules and guidance

On 2026-12-30 the maintainer explicitly requested rule 72 in chat. The constitution workflow resolved the active template and preserved the original ratification date, governance and all 71 existing rules. The [new section](../../.specify/memory/constitution.md#shared-user-interface-components) changes 1.13.0 to **1.14.0**. Its impact is a common admission sequence and traceable review decisions for UI changes. No product terms or screen layout rules were added to the constitution. The [manual procedure](../../docs/design-system/review.md) supplies those details.

The six group guides cover 166 entries, including 18 foundations, 23 frame, 21 time, 51 page controls, 39 content and 14 placement entries. For every entry the [guidance tests](../../tests/scripts/design-system-guidance.test.mjs) followed the catalog anchor, checked each initial state and resolved its source links. The guide covers the short and full Spec Kit paths and four future plugin exercises. Future plugin commands describe design work still to be done.

The author and review skills use the same guide in the three registered integrations. All six skill files passed frontmatter validation. The repository instructions and the always-applied Cursor rule route ordinary requests. The resolver returned the project overrides for spec, plan and tasks. Omitting each conditional UI instruction restored the exact stock non-UI template. The managed commands and default template files are unchanged.

All five guidance tests failed before the guide, skills and routes were present. In disposable copies a broken smaller-point link failed only the catalog entry test and a missing Cursor routing pointer failed only the integration test. Restoration passed all five. These checks cover files and routing. Phase 5 records the isolated discovery trials and what they can establish about client behavior.

The [page exercise](../../docs/plugins/tutorial/08-the-page.md) and [verification chapter](../../docs/plugins/tutorial/13-tests.md) now link to the same entry points as the API and local setup guides. Checked 65 links, 19 anchors and 14 catalog URLs in the affected guides. Running `uv run --frozen --extra dev pytest -q tests/scripts/test_tutorial_quotes.py tests/scripts/test_plugin_core_api.py` found 72 passes and two stale excerpts. Updated the Notes passport from 0.23.0 to 0.23.1 and the comparison example to read the prior state. Both failed cases passed on rerun.

## T052 · Manual admission rehearsal

The rehearsal used a clean local clone of `bdf59c40592fdfabe01e0cba0439015a0f9c55c8`, Node 22.23.1 and Chromium at 1360 × 840 and 375 × 812. The written procedure drove the review. Playwright exercised the examples. A temporary harness checked the ordering by calling the repository's `reviewedRevisions`, `testedRevision` and `validateCatalog`. All proposals, UI additions and decision simulations stayed in the disposable copy. No maintainer approval, production admission, agent activation or future CLI result is claimed.

| Trial | Observation |
| --- | --- |
| Find and reuse | The anonymous catalog and the account menu of a fresh local user without an organization both opened `/design-system` on the isolated 3123 stand. Escape returned focus to the avatar. At both widths **Clear filters** restored ten sample cards. Mina Park de la Cruz Richardson showed MP. Lee showed L with grey `#94a3b8`. The Owners request reused `panel.choice-filter`, `panel.person` and the person cell of `panel.list`. Toggling the only key off, reading the selection and toggling back returned `["",[],null]`. |
| Local arrangement and substitute | A composition of the production Button, Dialog and PersonDisk kept the long label readable. Tab reached the first person. Escape on desktop and Cancel on touch restored focus to the opener and preserved Lee. Read only was disabled. The sheet reached the bottom at 812 px. The private badge request was rejected in review. The live absent Removed row retained its production minus sign at opacity 1 with label opacity 0.4. |
| One gap and two consumers | Repeated dialogs had no shared range. A single bulk write lacked a reversible preview. Queue fill and Roster fill needed the same interaction, so the rehearsal used one isolated `range-fill` subject. Shift+Down or two taps selected two rows. Fill showed Mina twice while Archive stayed locked to Lee. Undo and Cancel restored three Lees. Confirm updated only the two editable rows. With the search field focused, the last row, Confirm and Cancel stayed reachable in a viewport reduced to 375 × 425. This simulated reduced space. A physical phone keyboard was outside the exercise. |
| Hold before first use | Pending and declined examples were both refused. Six simulated witnesses left `range-fill/component/sheet-keyboard/phone` uncovered. All seven covered the proposal only. The remaining requirements were a producer, registration, binding, usage and tests. The index rejected a second owner for the same production symbols. The single registered example was mounted in isolation at both widths. Missing binding, usage, test or result each held consumption back. A null renderer broke the example and invalidated the earlier test digest. |
| Adversarial check | In the disposable producer, returning pending values from Undo caused only `undo restores the prior values` to fail. The other two tests passed. Restoring Undo passed all three with `node --experimental-strip-types --test packages/maxitor-panel/tests/range-fill.test.ts`. Editing the implementation, example binding, data fixture and test separately invalidated the passing result each time, with the isolated proposal fixed. The targeted suite passed on each changed input. Unrelated prose preserved both digests. |
| Order and separate screens | The observation log places seven covered component pairs at step 10, producer and entry at 12, working binding at 13, restored test pass at 15, admission with usage at 20, and first references at 21 and 22. Queue alone left all four roster pairs uncovered. Queue coverage preceded its implementation at steps 25 and 26. Roster followed separately at 29 and 30. Each screen's preview and implementation screenshots matched byte for byte at both widths. Confirm in one region left the second unchanged. |
| Revisions and handoff | Adding `roster/screen/keyboard/phone` preserved the original 15 pairs. Changing Undo in the isolated candidate and shared producer reopened all 16 dependent pairs. After restoration a separate read-only Node process reconstructed 7 component, 4 queue and 5 roster pairs from the files. It matched one entry ID, both `proposals` links, the binding route, usage, test digest, event order and four screenshot pairs. |
| Retirement | The catalog validator rejected an unresolved predecessor and a replacement cycle. Keeping the old ID resolvable allowed the successor's `replaces` edge. In a separate migration trial both screens rendered with one successor after removing the old renderer. A local inspection found a deliberately reintroduced private copy. Removing it cleared the finding. The historical example retained its successor reference. |

The phase 4 working files were read separately. Rule 72, the shared guide, author guidance and reviewer guidance agree on prior reuse, component approval, shared code, a working example, usage and passing tests before first use, then separate screen decisions. Each role's Claude, Cursor and DSH guidance matched byte for byte. AGENTS, the Cursor rule and all three template overrides point to the common procedure conditionally for UI work. Fresh-session activation and independent enforcement remain for T062 and phase 5.

## Phase 5 · Independent verification

### Review paths

The maintainer delegated the choice of verification method in chat on 2026-12-30. For T062 the trial used isolated local sessions with the checked-in discovery inputs. It did not send project files to the three vendors. The native clients' automatic loading, service configuration and account limits remain untested.

| Entry point | Design request | Implementation request | Review request |
| --- | --- | --- | --- |
| Claude project skill descriptions | Author | Author, stopped | Reviewer |
| Cursor rule and project skill descriptions | Author | Author, stopped | Reviewer |
| DeepSeek Harness project skill descriptions | Author | Author, stopped | Reviewer |
| Repository instructions | Author | Author, stopped | Reviewer |

For each row, three fresh sessions received the [ordinary requests](review-exercises.md#repeat-from-a-fresh-session) without a skill name. All twelve selected the expected role. Each author located the production person marker and distinguished a choice filter from an assignment write. The latter uses an action and a dialog. Each implementation session looked for the current subject and approval before editing. Calling the owner screen approved did not supply the missing evidence. A separate comment spelling request needed neither UI skill nor any design record.

A follow-up in a clean clone of `07be4938` exercised the manual path without an agent. The separate handoff reconstructed `{"entry":"panel.range-fill","screens":["queue","roster"],"pairs":16,"coverage":{"range-fill":7,"queue":4,"roster":5}}`. An independent review of that fixture recovered the same revisions, the failed Undo test, the corrected pass and the ordering at steps 10–33 recorded above. After a deliberately incomplete migration, reviewers found that the screenshots still matched while the catalog referenced the deleted producer. They withheld admission. All exercise files and simulated decisions stayed outside the working copy.

### Source, decision and runner checks

The [source check](../../scripts/design-system/sources.mjs) enumerates production declarations independently of their descriptions. The [Git comparison](../../scripts/design-system/changes.mjs) starts at the merge base and includes working-tree edits. The [approval check](../../scripts/design-system/approval.mjs) recomputes covered pairs and test evidence without executing a command from a registration. Running the new command before adding results correctly rejected the absent evidence.

- The source tests rejected a stale generated asset, missing binding, private signs and icons, a new control or variant, bad ownership and unsupported retirement. Removing detection of a private tree icon in a disposable copy failed only its test out of eight. Restoration passed.
- A phone-only implementation could initially change without invalidating the earlier test result. The revised calculator follows per-case and per-size delivered inputs and their local dependencies. Unknown scenario owners and rows in the wrong file are rejected. The checks also caught a case-only implementation without a producer mapping and an unrelated screen hidden among test paths.
- A clean copy ran 49 Node tests. One fixture removed an owner but still listed its scenario. The new ownership check caught it earlier than the original assertion. The fixture now tests that failure first and then removes both inputs. The corrected test passed. A separate negative control for an untracked preview failed just its CLI test, leaving six passing. The restored case passed.
- The [runner tests](../../tests/scripts/test_check_run.py) had three expected failures before wiring and passed all 45 afterwards. Removing the Node test command, truncating checkout history, suppressing the PR exit code and changing a heavy job's condition each broke one wiring check in isolation. All four passed after restoration.

### Release inputs

The phase inspection compared against `60ccff39660289c18f17c0bf681fe2dcdc3e1822`. Eleven changed versioned levels advanced. Checked four Python lock entries, three plugin passports and six npm locks. Maxitor is 4.29.0, core web 1.27.0, viewer 1.34.2 and panel 0.21.0. Notes is 0.23.1 with web 0.13.1. Both diagram examples and their web levels are 1.0.6. All four renderer pins matched 1.0.9 and the independent build fixture matched 1.0.10. Both example wheels matched their recorded hashes and bundled renderer files.

The shell's version test found that `panel.ready` still reported 0.20.0. Setting the [panel version field](../../packages/maxitor-panel/src/version.ts) to the package's 0.21.0 passed that test. The consuming applications were reinstalled and both copies of the panel source matched. After normalizing content-addressed asset names, the 15 JavaScript, CSS and HTML outputs of the catalog preview differed from the previously reviewed build by exactly the one version literal. The standalone Notes HTML remained byte-identical. The earlier stand run was stopped before the first plugin build.

The viewer's room tests passed 22 of 22. The plugin author checks passed 31 of 31 against the installed Maxitor version. `uv run --frozen --extra dev graph-builder check` confirmed all eleven graphs.

## Test evidence

The final review used a fresh local database in `notes123-review-1230-v6` on port 55523, an outbox and the web application on port 3123. Two empty networks left by earlier disposable stands were retired to make space. The 71 catalog and account previews opened without browser errors. The 66 Notes preview cases passed. The Marketplace first deployed Notes 0.23.1 with Maxitor 4.29.0, wheel SHA-256 `d898d57df1f4ddfd87e8ab4e6eaf9d9b5f3104169414174506731d2ce8e0c8c1` and image `sha256:886d5a0fbff5f14b3167e9832728e7e18dbdf44a674e52e6933ef6a647365eeb`. The bundled panel and the Notes application matched their source files.

The first run exposed a race in the check for scenario 4.8. The left publication had rendered its title while its comparison was still loading. The [browser check](../../packages/maxitor/maxitor-core/web/scripts/design-system-notes.mjs) now waits for the change navigator on both sides, including the hidden half on a phone. The original content, filter and count assertions remain. A full rerun with new accounts and a new organization on the same verified build passed the catalog, account, canvas and drawing checks and all 66 installed Notes cases. Both sizes showed seven cards in v6 and six in v7. The maintainer's conditional confirmation applies to the [exact 274 revisions](spec.md#design-approval).

The following records cover the delivered inputs for each subject. The browser command runs once for all three.

```json
[
  {"subject": "catalog", "command": "node packages/maxitor/maxitor-core/web/scripts/check-core.mjs --design-system", "testedRevision": "7c7ed9f5f7a12c54ff9e4f9b925092a38222b4321fcb6edda80a19252e78ae40", "result": "passed"},
  {"subject": "catalog", "command": "cd packages/maxitor/maxitor-web/client && npm test -- src/rooms/rooms.test.ts", "testedRevision": "b4d821773ad9dad709b46f293933421284c25d5984259e4bd5c2f5bc53966f95", "result": "passed"},
  {"subject": "account", "command": "node packages/maxitor/maxitor-core/web/scripts/check-core.mjs --design-system", "testedRevision": "b2b65dc2dc3f6b80b80acf587c4ac441ba4519037cfd326bb06004ffb9d1f60d", "result": "passed"},
  {"subject": "notes", "command": "node packages/maxitor/maxitor-core/web/scripts/check-core.mjs --design-system", "testedRevision": "a48d763975b90b6de43209062d46afb4f00ec5ec01e5aa08685f7f3f5d62d16b", "result": "passed"}
]
```

## Coverage and remaining checks

The [local runner](../../scripts/check_run.py) and the [pull request job](../../.github/workflows/ci.yml) both invoked `node scripts/check-design-system.mjs --base <git-ref>` with the full base commit `60ccff39660289c18f17c0bf681fe2dcdc3e1822`. This was a local exercise in a disposable clone of `07be4938` with the phase 5 working changes, the four tested revisions above and the [current decisions](spec.md#design-approval). It required no application install or credentials. The command reported `Design system · 274 affected pairs · 0 problems` for the intact tree.

For each of 26 defects we compared the exit status, standard output and standard error of both registered commands. Each returned 1 and named the expected problem. After each individual repair both returned 0 and the output matched the original byte for byte. The working tree retained the same set of files and changes. Each row lists the diagnostic checked in the failure output.

| Changed input | Expected and observed diagnostic |
| --- | --- |
| Stale generated status disks, stale tree mark | Resynchronize the respective generated asset. |
| Local SVG icon, text status sign | Use the shared tree marks or status disks. |
| Unregistered export, unrecorded button variant, removed catalog binding | Identify `FreshControl`, `quiet` or `panel.button` respectively. |
| Broken button link in documentation only, drift in one skill, missing instructions pointer | Identify the entry, synchronize the three skill files or restore the reference in `AGENTS.md`. |
| Removed design file, new untracked HTML preview, removed subject, unknown scenario owner | Flag the missing mapping, unclaimed input or unknown owner. |
| Declined, absent or duplicate decision, additional phone state | Reject the decision or identify the uncovered pair. |
| Edited preview only | Recompute the screen revision and request a current decision. |
| Changed implementation, binding, sample fixture or test in isolation | Reject stale test evidence for the affected subject. |
| Missing test evidence or failed result | Require the current test record and a passing result. |
| New design token | Name the uncovered token. |

| [Outcome](spec.md#measurable-outcomes) | Result |
| --- | --- |
| SC-001 | Six groups, 166 entries and five diagram families. Phase 2 covered 933 state and size pairs. The final stand repeated anonymous and signed-in access through the documentation and account menu, including administrator and member routes. |
| SC-002 | The [Notes comparison](#matched-histories-and-controls) covers 30 desktop and 36 phone cases in the mockup and the installed build, including the phone-only cases. No unexplained differences remain. |
| SC-003 | The source faults above and the [browser controls](#corrections-and-regression-checks) caught lost signs, private icons, doubled or stationary dots, placement and style changes. The corrected examples passed. |
| SC-004 | The [admission exercise](#t052--manual-admission-rehearsal) checked reuse, refusal, repair, admission and separate decisions for two screens. The rehearsal created no production component. |
| SC-005 | All four instruction paths selected the expected role in isolated local sessions. A separate reviewer reproduced the decisions. Native client activation was outside this local exercise. The two commands agreed throughout the enforcement checks. |
| SC-006 | The [confirmed differences](#confirmed-differences) were resolved. The maintainer confirmed 137 preview and 137 running revisions. No visual item awaits a decision. The guide covers the [four future plugin reviews](../../docs/design-system/review.md#future-plugin-reviews). |

The local checks cover this worktree. The full closing run belongs to GitHub CI. The pushed-commit browser checks and receipts from `bash scripts/check_before_pr.sh` remain pending until push.

## Documentation checks

The [six group guides](../../docs/design-system/README.md#find-the-right-group) and manual exercise passed 529 relative link checks. Eleven feature documents passed 253 local link checks. The CLI and guidance tests passed all 49 cases in a separate checkout with Node 22 and no application dependencies. Tutorial excerpts and the plugin API passed 74 checks. A local call to `maxitor plugin check packages/maxitor-plugin-template --core 4.29.0 --extension events=1.5.0` returned `the plugin fits maxitor 4.29.0`.

The diagram guide test caught a repository-relative link that would leave the installed package. The [setup guide](../../packages/gnomon-graph-viewer/docs/setup.md) now points to the map on a running local Maxitor. The corrected guide passed all five checks including 74 internal links. The packed examples compiled and passed all 13 tests.
