---
description: "Implementation tasks for issue #145, shared diagrams for Maxitor and its plugins"
---

# Tasks · Shared diagrams for Maxitor and its plugins

[Issue #145](https://github.com/bystrovmaxim/gnomon/issues/145) · [Specification](spec.md) · [Plan](plan.md) · [Research](research.md) · [Data model](data-model.md) · [Quickstart](quickstart.md)

**Contracts** · [Drawing](contracts/viewer.md) · [Maxitor panel](contracts/panel.md) · [Private fixtures](contracts/fixtures.md) · [Delivery](contracts/delivery.md) · [Verification](contracts/verification.md)

## Execution rules

The seven phases follow [the plan](plan.md#implementation-sequence). Each checkbox describes one change or check. Paths are relative to the repository root. `[US1]` through `[US5]` identify stories. `[P]` marks independent tasks within a group.

- Follow the [constitution](../../.specify/memory/constitution.md) and [repository rules](../../AGENTS.md). Resolve critical analysis findings before coding. Keep AOA pinned and #64 changes separate from the diagram inputs.
- Check each development pin against the current source before building. Use focused tests first. Break the behavior under test, confirm only the intended test fails, restore and record the result. Keep the viewer usable at each step. Stop on a regression before moving the next family.
- Keep one phase per authorized commit. Update affected contracts, locks, versions and dated package changelogs with the change. Refresh changed service graphs after focused tests. Tick an issue phase only after its commit.
- Keep the two graph revisions fixed. Test normal manual installation in a disposable demo. Run the library version comparison in separate build directories without publishing any test variants.

## Phase 1 · Record the existing viewer

**Goal** · Capture the invitation example and performance before changing a drawing or import. Use production build `fa21a9d12b94da10728a43197df5d06fb941beff`.

- [X] T001 Record the five families, readers, entry points, saved links, tools, comparisons and current gaps from `packages/maxitor/maxitor-web/client/src/components/pages/DiagramWorkspacePage/DiagramWorkspacePage.tsx` in `specs/092-shared-diagrams/reference.md`.
- [X] T002 [P] Load the [two pinned Maxitor revisions](contracts/fixtures.md#fixed-input) through `packages/maxitor/maxitor-web/tests/fixtures/stand_in_port.py` in `tests/shared_diagrams/reference_source.py`. Verify their hashes and schemas. Keep the retained-ID rename in memory for the viewer only.
- [X] T003 [P] Script the [invitation journey](spec.md) in `tests/shared_diagrams/browser/reference.ts` for Chromium, Firefox and WebKit. Save images, requests, identities, links, signs, counts, step order and details for all families, ten ERD combinations and supported comparisons at both widths.
- [X] T004 [P] Use `packages/maxitor/maxitor-web/client/scripts/generate-large-graph.ts` to freeze a 30-copy map and one ERD targeting 1,000 tables (1,020 in whole copies). Record generation options, actual sizes and hashes in `specs/092-shared-diagrams/reference.md`.
- [X] T005 Reuse `packages/maxitor/maxitor-web/client/scripts/measure-map.ts` and `packages/maxitor/maxitor-web/client/scripts/measure-erd.ts` for [single-viewer measurements](contracts/verification.md#matched-measurement-protocol). Extend `followEveryDiagram` in `packages/maxitor/maxitor-web/client/scripts/check-layout-determinism.ts` with [two Follow measurements](contracts/verification.md#follow-measurements) for the current viewer. Record the delay to the first visible change and the intervals between visible movement frames on the follower. Capture raw browser timestamps. Use polling only to wait.
- [X] T006 Before the first sample, lock the operations, per-run statistics, inputs, browser versions, hardware, fonts, viewports, settings and cache conditions in `specs/092-shared-diagrams/reference.md`. In `tests/shared_diagrams/test_reference.py` reject a wrong revision, missing case or changed condition.
- [X] T007 Add and run the [baseline](quickstart.md) check in `tests/shared_diagrams/check-diagrams.py` from a clean source tree with isolated caches. Capture both Follow measurements before extraction. Record artifact hashes, raw evidence locations and prior misses including #87 in `specs/092-shared-diagrams/reference.json`.

**Checkpoint** · Replay the reference, including the three invitation relationships and the separate rename. Verify that `InvitationAcceptedEvent` is marked changed in Diff, that its five fields are unchanged and that the [comparison](quickstart.md#2-check-the-existing-viewer) reports four added node properties. The production viewer is unchanged.

## Phase 2 · Extract the library through the current viewer

### Shared foundations

- [X] T008 [P] Test the [typed boundary](contracts/viewer.md) in `packages/gnomon-graph-viewer/tests/contract.test.ts`. Cover immutable inputs, authorized reads, explicit source, scope, ordered revisions, local notices, silent host commands and failures.
- [X] T009 [P] Test the [release inputs](contracts/delivery.md#release-inputs-and-checks) in `tests/packaging/test_diagram_releases.py`. Reject a changed, missing, extra or unsafe file and a self-approved digest.
- [X] T010 Create `packages/gnomon-graph-viewer/package.json`, its npm lock, `tsconfig.json` and `version.toml`. Use one host React runtime, typed drawing and panel entries and lazy engines. Generate the source and asset digest in `packages/gnomon-graph-viewer/scripts/release.mjs`.
- [X] T011 Define the typed input, family readers, commands, notifications, failures and release identity in `packages/gnomon-graph-viewer/src/index.ts`. Add each family's concrete types with its first use.

### User Story 1 · Trace the invitation in the existing viewer (P1)

**Independent check** · Open the same saved link with neither plugin installed. Compare one family with its reference before starting another. Each move includes the existing tests, the viewer import and removal of the displaced implementation.

#### Bind the host, then move one family at a time

- [X] T012 [US1] Test saved URLs, settings, reader calls and comparison order in `packages/maxitor/maxitor-web/client/src/api/diagramReader.test.ts`. Include reversed and identical pairs, original values, a retained-ID rename and absent change kinds.
- [X] T013 [US1] Connect the viewer in `packages/maxitor/maxitor-web/client/src/api/diagramReader.ts`. Pin the local package in the client npm lock and `packages/maxitor/maxitor-web/client/renderer.lock.json`. Keep routing, current sessions and network decisions in the viewer.
- [X] T014 [US1] Bind one drawing region in `packages/gnomon-graph-viewer/src/shared/Diagram.tsx`. Keep focus, selection, bounds and camera local. Share comparison and tool logic as families adopt it. Reuse `StatusDisk`, `StatusIcon` and `changeFilterRows`.
- [X] T015 [US1] Pin the invitation lifecycle in `packages/gnomon-graph-viewer/tests/lifecycle.test.ts`. Compare the initial state, `sent` to `accepted`, marks, outcomes and both Dot directions.
- [X] T016 [US1] Move `LifecycleFsmViewer` to `packages/gnomon-graph-viewer/src/lifecycle/LifecycleFsmViewer.tsx`. Switch only the lifecycle entry in `packages/maxitor/maxitor-web/client/src/components/pages/DiagramWorkspacePage/DiagramWorkspacePage.tsx` and replay T015 and its saved link.

**First working increment** · The lifecycle comes from the package. The other four drawings still use their original paths.

- [X] T017 [US1] Cover system and domain actors, `AccountRole`, `AcceptInvitationAction`, four layouts, one-hop links and directions in `packages/gnomon-graph-viewer/tests/use-cases.test.ts`.
- [X] T018 [US1] Move both use-case entry points to `packages/gnomon-graph-viewer/src/use-cases/UseCaseDiagramViewer.tsx`. Check the production actor asset and both viewer paths.
- [X] T019 [US1] Pin domain, event and action roots, method ports, fields, counts and expansion in `packages/gnomon-graph-viewer/tests/events.test.ts`.
- [X] T020 [US1] Move the existing event explorer and view model to `packages/gnomon-graph-viewer/src/events/EventsExplorer.tsx`. Verify `holds` and `emits` and the supported controls.
- [X] T021 [US1] Test all ten layout and grouping combinations, field ports, the three invitation edges, frames, folds, missing storage, worker errors and repaint without layout in `packages/gnomon-graph-viewer/tests/erd.test.ts`.
- [X] T022 [US1] Move ERD to `packages/gnomon-graph-viewer/src/erd/ErdViewer.tsx` with its layout helpers and `erdLayout.worker.ts`. Keep lazy Graphviz, fresh FDP, the post-pass and existing determinism checks.
- [X] T023 [US1] Test progressive overview, area and union reads, zoom return, eviction, culling and positions in `packages/gnomon-graph-viewer/tests/map.test.ts`. Reject an eager whole-map read.
- [X] T024 [US1] Move the existing Sigma map to `packages/gnomon-graph-viewer/src/map/MapViewer.tsx` and `packages/gnomon-graph-viewer/src/map/mapEngine.ts`. Verify the existing viewer camera, overlays, levels, controls and retained views.
- [X] T025 [US1] Retarget `packages/maxitor/maxitor-web/client/scripts/check-layout-determinism.ts`, affected probes and `scripts/sync-status-disks.mjs`. Supply the locked package to `packages/maxitor/maxitor-web/Dockerfile` and `.github/workflows/publish.yml`. Check clean Vite builds, worker loading and one source per family. Wire the `viewer --reference` comparison into `tests/shared_diagrams/check-diagrams.py`.

**Checkpoint** · The current viewer alone covers every original entry point. See the [phase 2 results and image review](viewer-check.md). Server preparation, APIs, graph format and room behavior remain unchanged.

## Phase 3 · Two small Maxitor plugins

### User Story 2 · Show the example in a standard plugin (P1)

**Independent check** · Start with the lifecycle in A. Once A can show all five families, reuse the example in B. Install each alone and both together through the local marketplace. The viewer server stays off.

#### One read-only example

- [X] T026 [P] [US2] Compare the private reads against the [capture inventory](contracts/fixtures.md#required-coverage-of-the-capture) in `tests/shared_diagrams/test_fixture_reads.py`. Cover single, reversed and equal revisions, all families, progressive areas and exact detail origins.
- [X] T027 [P] [US2] Test history, diagram and detail reads with the [authentication matrix](contracts/fixtures.md#authentication-and-roles) in `tests/shared_diagrams/test_member_access.py`. Cover member, administrator, nonmember, former member, bad tokens, mixed claims, wrong audience or organization, and revocation. With [access only to revision A](contracts/fixtures.md#access-to-revision-a-only), verify that history exposes only A and reads for B or Now are denied without substitution. Denied reads return no protected data.
- [X] T028 [P] [US2] Test the [standard page](contracts/fixtures.md#page-ownership) in `packages/gnomon-graph-viewer/tests/panel.test.tsx`. Require one set of tools, correct counts, one step handler where supported and one selection followed by a deliberate clear. A failed detail cannot clear the selection.
- [X] T029 [US2] Capture the fixed pair once in `tests/shared_diagrams/capture.py` through the existing viewer test client and comparison engine. Wait for map areas. Store only the private reads, hashes and [Diff anchor index](contracts/fixtures.md#follow-in-diff) in the fixture. Remove secrets and temporary paths.
- [X] T030 [US2] Create the [Diagrams A package](contracts/fixtures.md#plugin-identities-and-privileges) in `packages/maxitor-plugin-diagram-a/pyproject.toml` with the standard SDK 2 entry, passport 5, navigation 4, history 2, version, health and graph exporter. Stage the shared source from `tests/shared_diagrams/plugin/` into A with `tests/shared_diagrams/stage_examples.py`. Use a read-only backend with no schema or business subscription.
- [X] T031 [US2] Implement the injected resource in `tests/shared_diagrams/plugin/fixture_controller.py` and the authorized milestone read in `tests/shared_diagrams/plugin/history/list_diagram_milestones_action.py`. Limit reads to known keys. Resolve dates by the [two fixed UTC points](contracts/fixtures.md#fixed-input), with no data before the first. Now resolves to B. Deny an unavailable revision without substitution.
- [X] T032 [US2] Implement `tests/shared_diagrams/plugin/actions/read_diagram_action.py` and `tests/shared_diagrams/plugin/actions/read_detail_action.py` with frozen Params and Result, explicit state and ordered aspects. Authorize both sides of comparisons and the exact origin of a shared detail. Use `@depends` and the box for reusable actions.
- [X] T033 [US2] Register the three reads in `tests/shared_diagrams/plugin/app.py` with thin gateway adapters and explicit connections. Reuse the Notes `JwtAuthCoordinator`, EdDSA, issuer, audience, `exp`, `session_id_claim="sid"` and `CORE_ROLES`. Check organization and `@check_roles(MemberRole)`. Disable shared caching.
- [X] T034 [US2] Implement the adapter in `packages/gnomon-graph-viewer/src/panel/DiagramPanel.tsx`. Supply the drawing, native canvas binding, typed tools and handlers. Keep `PanelDocument` and `PanelPage` in the plugin. Start with one lifecycle.
- [X] T035 [US2] Use one `PanelDocument` with the plugin version in `packages/maxitor-plugin-diagram-a/web/app/layout.tsx` and one `PanelPage` in `packages/maxitor-plugin-diagram-a/web/app/[org]/page.tsx` or its directly imported sibling. Bind native history and authorized readers. Check the lifecycle in a focused page test using A's staged source before adding another family.

#### Add the other families and the second consumer

- [X] T036 [US2] Bind the remaining families in order through `packages/gnomon-graph-viewer/src/panel/tools.tsx`. Select views from the native Applications and Domains tree. Reuse the standard filter, bar, card and step slots, production icons and the [native moment rules](contracts/panel.md#panes-and-commands). Test each family in A before continuing. Check zero unauthorized prefetches on first load.
- [X] T037 [US2] Test independence, SDK frontend checks, private resources, declared dependencies and offline builds for both packages in `tests/packaging/test_diagram_plugins.py`. Require self-contained wheels from direct builds and source distributions.
- [X] T038 [US2] Create `packages/maxitor-plugin-diagram-b/pyproject.toml` with B's own passport, entry, navigation, page, version and pin. Extend `tests/shared_diagrams/stage_examples.py` to stage the same example into B with its own `web/app/layout.tsx` and `web/app/[org]/page.tsx`. Verify parity at discovery and packaging. Keep both packages independent. Update workspace membership and `uv.lock`.
- [X] T039 [US2] Package each pinned release, locks, private data and SDK evidence through `packages/maxitor-plugin-diagram-a/hatch_build.py` and `packages/maxitor-plugin-diagram-b/hatch_build.py`. Use the [normal builder](contracts/delivery.md#release-inputs-and-checks). Check worker, WASM, glyphs, fonts and lazy chunks. Add only missing required inputs through `scripts/make_npm_list.py` or `packages/maxitor/hatch_build.py`.
- [X] T040 [P] [US2] Test the [demo identity rules](contracts/fixtures.md#demo-package-identity) in `tests/scripts/test_core_stand_events.py`. Cover first publication, identical repeat, new version and conflicting bytes. Verify manual installation, preserved existing offers and no diagram entries in the production profile.
- [X] T041 [P] [US2] Script the ten plugin and family journeys in `tests/shared_diagrams/browser/plugins.ts`. Intercept viewer traffic. Check one page per frame, the three invitation edges, the original toolbar for each view, hover cards, individual use case domains, both revisions, One, Diff and split, a failed read and retry. In each plugin run the [restricted checks](contracts/fixtures.md#access-to-revision-a-only) separately. Open revision A by date in One with no comparison or requests for B. Verify denial on a direct link to B.
- [X] T042 [US2] Add only Diagrams A and B to the demo workflow in `scripts/core_stand_events.py` reached by `scripts/core-stand.sh`. Preflight both by package name, version and wheel SHA-256. Reuse identical entries, publish new versions once via `add-wheel` and require a version bump on conflicting bytes. Keep Notes, Event Log and the marketplace UI unchanged.
- [X] T043 [US2] Run `plugins --local-demo` in `tests/shared_diagrams/check-diagrams.py` on fresh local instances. Verify two active offers after repeated setup and zero automatic installations. Install A alone, B alone and both together as administrator. Record the approved hashes, member results, tool behavior and zero viewer requests.

**Checkpoint** · Each wheel works alone. Active members can use both revisions. A restricted test reader sees only permitted data.

### User Story 3 · Follow a colleague across diagrams (P1)

**Independent check** · Anna leads, Boris follows on a smaller screen, Vera stays independent. Repeat the [native exercise](contracts/panel.md#native-behavior-to-verify) in both plugins.

- [X] T044 [P] [US3] Test the native camera in `packages/gnomon-graph-viewer/tests/panel-camera.test.tsx`. Cover pan, wheel, pinch, drag, zoom extremes, fit, insets, resize, round trips and a single effect per gesture.
- [X] T045 [P] [US3] Test both Follow routes for each plugin in `tests/shared_diagrams/test_follow_access.py`. Reuse T027. Exercise the [Diff probes](contracts/fixtures.md#follow-in-diff) for two values with the same ID, additions, removals, either grant alone, both grants, neither and revocation. Require both participants to pass independently.
- [X] T046 [P] [US3] Script the three readers in `tests/shared_diagrams/browser/follow.ts`. Cover all families, phone and split, focus, card, click, tab changes, temporary exploration, return, reconnect and Stop. Check read-only behavior and revocation during a card read. Test [page and record denials](contracts/panel.md#native-behavior-to-verify) separately. Verify that a reader with access to only one revision sees no Diff.
- [X] T047 [US3] Bind `MaxitorCanvas` in `packages/gnomon-graph-viewer/src/panel/camera.ts` using the [camera contract](contracts/panel.md#camera-agreement). Apply SVG or Sigma movement once. Keep host updates silent. Preserve the original viewer gestures.
- [X] T048 [US3] Project visible SVG and WebGL targets in `packages/gnomon-graph-viewer/src/panel/anchors.ts`. Verify stable occurrences, ordered Diff origins, fractional points and pane-local bounds after resize, fold and reveal. Suppress hidden targets. Limit any necessary panel binding to a demonstrated missing capability and verify existing defaults.
- [X] T049 [US3] Implement `FollowContractAction` in `tests/shared_diagrams/plugin/actions/follow_contract_action.py` and `ReadFollowAnchorAction` in `tests/shared_diagrams/plugin/actions/read_follow_anchor_action.py` with their own Params and Result. Stage both into each plugin. Register `GET follow-contract` and `GET follow-anchor` separately with the T033 checks. Keep Follow v1. Check both Diff revisions and the displayed origin on every probe.
- [X] T050 [US3] Bind focus, selection, movement and cards in `packages/gnomon-graph-viewer/src/panel/DiagramPanel.tsx`. Build fresh wheels with the updated actions for the isolated tests. Run T046 for both plugins. Let Maxitor retain the last permitted page when the destination page is denied. On an accessible page, suppress denied records, their feedback and late results without interrupting Follow. Verify no duplicate controls, extra sessions, remote writes or echoes.

**Checkpoint** · The right object receives feedback in each pane. Vera's view stays independent.

### User Story 4 · Keep two diagrams independent (P2)

**Independent check** · Change or replace one of two views with overlapping IDs. The other keeps its state and remains interactive.

- [X] T051 [P] [US4] Cover stale reads, late layouts, replacement, revocation and disposal in `packages/gnomon-graph-viewer/tests/lifetime.test.ts`. Exercise invalid endpoints, empty filters, unsafe labels, unsupported inputs, unavailable assets and local recovery in `packages/gnomon-graph-viewer/tests/recovery.test.tsx`.
- [X] T052 [P] [US4] Script two regions in `tests/shared_diagrams/browser/isolation.ts` with overlapping IDs, different settings, delayed results, focus changes, hidden resize, close and resource counts. Include editable page controls.
- [X] T053 [US4] Isolate input generations and cancel obsolete work in `packages/gnomon-graph-viewer/src/shared/lifetime.ts`. Validate input before drawing. Clear protected results on denial. Keep failures local and allow retry after correction.
- [X] T054 [US4] Scope styles, SVG IDs, focus and listeners in `packages/gnomon-graph-viewer/src/shared/Diagram.tsx` and `packages/gnomon-graph-viewer/src/shared/diagram.css`. Suspend hidden work, remeasure on reveal and release observers, timers, workers and graphics resources on close.
- [X] T055 [US4] Use `tests/shared_diagrams/plugin/web/TwoRegions.tsx` for the two-region test. Bind the single page's controls and frame publication only to the active region. Run `isolation --cycles 20`. Require zero stale results or interference and the original active count after each cycle.

### Phase 3 service inventory

- [X] T056 Register both `build_graph.py` exporters in `graph-builder.toml` and the existing service checks. Discover roles and actions in fresh processes. After focused tests pass, run `./update-graphs.sh`. Verify the generated files with `tests/scripts/test_graph_files.py` and include them in this phase.

**Checkpoint** · Both examples use the same drawing source and independent wheels. The [phase 3 checks](plugin-check.md) cover both installed packages, including their generated graphs. Keep the verified example inputs for the library builds.

## Phase 4 · User Story 5 · Change the drawing library in A (P2)

**Independent check** · Follow the [library build comparison](contracts/delivery.md#independent-library-builds). R1 and R2 are compatible releases of `gnomon-graph-viewer`. Use the original plugin sources and the same two graph revisions throughout.

- [X] T057 [P] [US5] Verify reproducible library contents in `tests/packaging/test_diagram_releases.py`. Reuse T009 to reject a changed drawing asset against its approved digest before bundling.
- [X] T058 [P] [US5] In `tests/shared_diagrams/test_library_versions.py`, assert that the examples load R1/R1, R2/R1 and R1/R1 in order. Check the actual library digests, both graph hashes and the reference drawings. Fail if B is rebuilt or changed.
- [X] T059 [US5] Prepare two verified library releases in `tests/shared_diagrams/releases.py`. Use the existing frontend build with isolated inputs. Build A and B with R1. Preserve B's output and its digest.
- [X] T060 [US5] Add `library-versions` to `tests/shared_diagrams/check-diagrams.py`. Change only A's library pin and staged files to R2 and rebuild A. Restore the original R1 pin and files and rebuild A again. Open both examples at each step with the same fixture reads.
- [X] T061 [US5] Run the comparison outside the checkout with the distributed examples. Record the loaded library versions, digests and drawing results in `specs/092-shared-diagrams/delivery.md`. Confirm A returns to the original R1 library digest and B retains the original build.

**Checkpoint** · A loads R1 → R2 → R1. B uses one unchanged R1 build. The exercise makes no changes to the marketplace or installed plugins.

## Phase 5 · Verify behavior and performance

**Goal** · Close regressions introduced by the extraction. Leave existing [#87](https://github.com/bystrovmaxim/gnomon/issues/87) gaps visible. Use the [acceptance matrix](contracts/verification.md).

- [X] T062 [P] Test the verdict in `tests/shared_diagrams/test_measurements.py`. Reject a budget breach hidden by rounding, a missing pair, missing or incomplete follower samples, inconsistent conditions, a lost target and an incomplete large ERD. A faster unrelated operation cannot offset a slower one.
- [X] T063 [P] Exercise semantic and visual comparison in `tests/shared_diagrams/test_parity.py`. Catch an incorrect port, missing sign, swapped panes, changed step order and an unexplained image difference.
- [X] T064 Use `tests/shared_diagrams/browser/reference.ts` to compare the final viewer with T007 in all three engines. Check the original addresses, reads, five families, ten ERD combinations, layouts and comparisons on both widths. Record and review every visible difference.
- [X] T065 Add and run `measure --reference <path> --pairs 5` in `tests/shared_diagrams/check-diagrams.py`. Alternate untouched and candidate production builds under the [frozen conditions](contracts/verification.md#matched-measurement-protocol). Record raw samples and medians for the large map and the 1,000-table ERD. Run the same T005 Follow scenario on both builds and compare the two follower metrics separately. Require each unrounded median to stay within its [agreed budget](contracts/verification.md#operation-budgets), all met targets to hold and the 1,000-table ERD to remain complete and interactive.
- [X] T066 Reconcile SC-001 through SC-006 in `specs/092-shared-diagrams/verification.md`. Keep failed evidence. Fix regressions and rerun only affected checks. Register focused automated checks with the existing groups in `scripts/check_run.py`. Keep machine-specific timing outside CI.

[Phase 5 results](verification.md) · On 2026-12-18 the maintainer accepted the six budget misses and one missed absolute target on the two large fixtures for this build. Keep the measurements and the unchanged thresholds.

**Checkpoint** · Record every measured condition and reader journey, including any accepted exceptions for the tested artifacts.

## Phase 6 · Ship the complete guide

**Goal** · A Maxitor developer, plugin author or maintainer can run the examples using the distributed materials and documented prerequisites.

- [X] T067 Check the public API inventory, internal links and expected example results in `tests/scripts/test_diagram_guide.py`. Check the extension walkthrough against the actual lifecycle entry, reader, component and tests. Fail if a symbol, default or result is missing. Connect the `guide` check in `tests/shared_diagrams/check-diagrams.py`.
- [X] T068 [P] Link the guide from `packages/gnomon-graph-viewer/README.md` and `docs/README.md`. Document prerequisites, tested combinations, setup, viewer integration, manual demo installs, exact library pins, compatibility, migration and how to restore a prior library version in `packages/gnomon-graph-viewer/docs/setup.md`.
- [X] T069 [P] Describe all public inputs, family data, options, defaults, authorized readers, results, commands, notices, errors and recovery in `packages/gnomon-graph-viewer/docs/api.md`. Verify and ship [how to add a diagram family](../../packages/gnomon-graph-viewer/docs/adding-a-diagram.md) from typed scope and reads through interaction, tests, release and consumer pin. Use the invitation lifecycle as the worked example.
- [X] T070 [P] Cover permissions, Now, comparison, camera, Follow, cards, keyboard access, focus, styling, icons, workers, assets, cleanup and troubleshooting in `packages/gnomon-graph-viewer/docs/maxitor.md`.
- [X] T071 [P] Include runnable examples and expected results in `packages/gnomon-graph-viewer/docs/examples/families.tsx` and `packages/gnomon-graph-viewer/docs/examples/interactions.tsx`. Reuse the test plugins for all five families, selection, permissions, Now, Follow, camera, resizing, two regions, invalid input, retry and cleanup.
- [X] T072 Follow [the clean walkthrough](quickstart.md) with the distributed packages, examples and tests outside the checkout. Verify normal installation, the T061 library builds and `guide`. Record coverage and results in `specs/092-shared-diagrams/verification.md`.

[Phase 6 results](verification.md#distributed-guide-and-examples) · The package already includes `docs/`. The examples ship there without changing the tested renderer or its consumer pins.

**Checkpoint** · SC-007 covers every public item, every example gives its documented output and all internal links resolve.

## Phase 7 · Prepare the release

- [X] T073 Verify the generated graphs against `graph-builder.toml`. If service definitions changed, regenerate with `./update-graphs.sh` after focused tests. Leave the AOA pin and fixed graph inputs unchanged.
- [X] T074 Verify all affected `version.toml` levels, plugin passports, npm and Python locks and exact consumer pins. Rebuild and recheck changed artifacts only. Match all seven acceptance results to the final artifacts in `specs/092-shared-diagrams/verification.md`.
- [X] T075 Finalize `packages/gnomon-graph-viewer/CHANGELOG.md` and affected package changelogs. Write one plain-language release article in `docs/CHANGELOG.md` last.

[Release evidence](verification.md#release-checks) · The two example releases and the reviewed drawing package keep their original identities.

**Checkpoint** · Show the diff and wait for explicit commit or publication instructions. Follow the repository's PR and browser rules on the authorized push.

## Dependencies and execution order

| Phase | Steps | Ready to continue when |
| --- | --- | --- |
| 1 | T001–T007 | The unchanged viewer has a reproducible baseline. |
| 2 | T008–T025 | One family at a time passes its viewer journey. US1 stands alone. |
| 3 | US2 T026–T043 → US3 T044–T050 → US4 T051–T055 → T056 | Both plugins run independently and share the tested source. |
| 4 | US5 T057–T061 | Rebuilding A with a different drawing library leaves the original B build unchanged. |
| 5 | T062–T066 | The report includes the results and the accepted performance exception. |
| 6 | T067–T072 | The distributed guide and examples pass. |
| 7 | T073–T075 | Release artifacts agree with the evidence. |

## Parallel work

Independent groups are T002–T004 after T001, T008–T009 after T007, T026–T028 after T025, T040–T041 after T039, T044–T046 after T043, T051–T052 after T050, T057–T058 after T056, T062–T063 after T061 and T068–T071 after T067. Keep the family moves, runs on the same stand and timing measurements sequential.

## Requirements and evidence

| Requirement | Primary tasks | Acceptance |
| --- | --- | --- |
| FR-001 · Single versioned implementation | T008–T025, T034–T039 | SC-001, SC-003, SC-005 |
| FR-002 · Existing sources, routes and preparation | T001–T004, T012–T013, T016–T025, T064 | SC-001, SC-006 |
| FR-003 · Family tools and production signs | T014–T024, T028, T034–T036, T041, T064 | SC-001, SC-003 |
| FR-004 · Host moments and comparisons | T012–T014, T026, T031–T036, T045–T050 | SC-001, SC-002, SC-003 |
| FR-005 · Typed reads, identity and examples | T002, T008–T014, T026–T036, T041–T043 | SC-003, SC-004 |
| FR-006 · Native camera and collaboration | T034–T036, T044–T050, T055 | SC-002 |
| FR-007 · One effect and no echoes | T028, T044–T050 | SC-002, SC-003 |
| FR-008 · Member access and revocation | T027, T031–T033, T036, T041, T043, T045–T055 | SC-002, SC-003, SC-004 |
| FR-009 · Independent regions | T014, T048, T051–T055 | SC-004 |
| FR-010 · Local failures, safety and retry | T008, T028, T041, T051–T055 | SC-003, SC-004 |
| FR-011 · Packaged assets, service graphs and manual demo offers | T009–T010, T013, T025, T030, T037–T043, T056–T060, T073–T074 | SC-005 |
| FR-012 · Independent library versions | T057–T061, T072 | SC-005 |
| FR-013 · Reference and regression gates | T001–T007, T025, T043, T050, T055, T061–T066, T074 | SC-001 through SC-006 |
| FR-014 · Complete documentation | T067–T072, T074–T075 | SC-007 |

## Implementation strategy

Start with the reference alone. Review the working lifecycle in the existing viewer before the other moves. Check A's first view before wiring the other families and B. Reuse the example inputs for the build comparison and guide. Only the regular demo wheels go to the local marketplace.
