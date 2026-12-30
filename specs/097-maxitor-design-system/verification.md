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

The [core](inventory/core.json), [panel and tokens](inventory/panel.json) and [diagrams](inventory/diagrams.json) files hold the authoritative inventory. Published the [inventory](https://github.com/bystrovmaxim/gnomon/issues/123#phase-1-inventory) and [confirmed differences](https://github.com/bystrovmaxim/gnomon/issues/123#confirmed-differences) in #123. Count each entry in its primary group. References connect shared controls, host placements and related implementations.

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
