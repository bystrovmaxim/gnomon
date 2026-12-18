# Research · Shared diagrams

**Scope** · [#145](https://github.com/bystrovmaxim/gnomon/issues/145) · 2026-12-17 · [Specification](spec.md)

The observations below use the checkout at `fa21a9d1`. Proposed package names, artifacts and tests describe future implementation. No timing or browser result is inferred from a code review.

## 1. Keep the viewer operational throughout extraction

**Decision.** Capture the viewer at this commit before moving any family. Move a single family, switch the viewer to the package, compare against the same inputs, then move the next family. Keep the original page selectors, address handling, persistence, session and transport in the application. Keep common drawing and interaction logic in one source tree.

**Rationale.** [DiagramWorkspacePage](../../packages/maxitor/maxitor-web/client/src/components/pages/DiagramWorkspacePage/DiagramWorkspacePage.tsx) dispatches several entry points for the same five families. [The client](../../packages/maxitor/maxitor-web/client/src) owns routes, details, settings and history. Splitting at the page boundary would carry all of that into each plugin. [The present diagram surfaces](../../packages/maxitor/maxitor-web/client/src/rooms/diagramSurface.ts) already have a host. Their existing behavior is part of the reference.

**Alternatives considered.** A rewrite would invalidate the baseline. A second viewer inside an iframe would duplicate the shell and collaboration. A website kit would add a publication workflow unrelated to either Maxitor consumer.

## 2. Preserve the data path and the work each engine performs

**Decision.** Use typed reads at the granularity of present requests. Let the browser keep its present layout responsibilities. Move existing view models, layout, hit testing, painters and fixed tool definitions with their family. Separate style updates from layout. Keep the expensive engines lazy.

**Rationale.** [MapViewer](../../packages/maxitor/maxitor-web/client/src/components/diagrams/MapViewer/mapEngine.ts) reveals areas progressively and uses Sigma, WebGL and overlays. [The ERD client](../../packages/maxitor/maxitor-web/client/src/lib/erdLayoutClient.ts) delegates to a [worker](../../packages/maxitor/maxitor-web/client/src/workers/erdLayout.worker.ts). Persistent worker queues and retained map views need explicit owners when two views coexist. Layout inputs, graph order, font metrics, palette and worker behavior influence visible output. The [existing diagram route tests](../../packages/maxitor/maxitor-web/tests/test_api_diagram_routes.py) provide paired server examples.

**Alternatives considered.** Fetching the entire map, eagerly loading every layout, doing a JSON round trip on every repaint or porting server preparation into TypeScript changes cost and sometimes meaning. A general graph transformation API would expose work the caller does not need to perform.

## 3. Choose one real comparison for both plugins

**Decision.** Pin two versions of `packages/maxitor/maxitor-web/graph.json`. Use the existing server's comparison logic to produce expected results. Keep the pins independent of renderer releases. [Fixture contract](contracts/fixtures.md) gives the exact hashes, times and read matrix.

| Verified from git | Earlier · ed08652a | Later · a438beaa |
| --- | --- | --- |
| Protocol | 2.0 | 2.1 |
| Nodes | 1,504 | 1,843 |
| Edges | 2,087 | 2,514 |

**Rationale.** Both contain the complete invitation journey, including all three invitation relationships. The current comparison found 349 added, 10 removed and 99 changed nodes and 446 added and 19 removed edges. `InvitationAcceptedEvent` gained `organization`, `pairs`, `payload` and `qualified_name`. Per-view counters still follow their present filters and comparison rules. The pair has no retained node ID with a changed caption. Exercise a rename on a temporary in-memory copy for Story 1, preserve its ID and compare through the same reader. Do not write a third revision.

**Alternatives considered.** Fixed graph inputs let the same drawing be compared across library builds. The two examples in the [test history port](../../packages/maxitor/maxitor-web/tests/fixtures/stand_in_port.py) cover different graphs. Substituting two verified Maxitor blobs in that harness preserves a single source.

## 4. Ship private example reads in each plugin

**Decision.** A maintainer prepares the bounded fixture once through the existing viewer in a temporary test environment. Include its immutable read index and data as backend package resources in both source distributions and wheels. The plugin serves only authorized requests for its own example via the normal gateway.

**Rationale.** [Graph store](../../packages/maxitor/maxitor-web/maxitor/web/api/graph_store.py) and [map reads](../../packages/maxitor/maxitor-web/tests/test_map_reads.py) already handle selected revisions, comparisons and asynchronous map preparation. A controlled capture lets the plugins exercise the same reads while the viewer server is stopped. Normal installation and CI can operate without git history. The package does not need a backend of its own.

**Alternatives considered.** A viewer URL makes the example dependent on a running service. A public JSON file discloses the second revision even when an automated reader is restricted. A new production exporter, data path or store would widen scope.

## 5. Give native Maxitor one camera and one collaboration surface

**Decision.** Preserve viewer gestures in its adapter. In a plugin delegate gestures and shared frames to [MaxitorCanvas](../../packages/maxitor-panel/src/canvas/MaxitorCanvas.tsx). Drive the drawing with a single absolute camera. Provide semantic bounds on the receiving page. Use existing [PanelPage](../../packages/maxitor-panel/src/PanelPage.tsx), [Follow](../../docs/plugins/tutorial/12-presence-and-following.md), Now, cards and comparison panes.

**Rationale.** Independent native Sigma controls would apply a gesture a second time. [GroupPointers](../../packages/maxitor-panel/src/canvas/GroupPointers.ts) needs real positions on each device. WebGL objects lack DOM targets. A lookup in the plugin's module alone cannot cover another bundle. Use the existing anchor protocol with visible, scoped projections. Test extremes of the existing zoom ranges and the mobile pane layout. Start with the package adapter. Only a demonstrated gap in visible target resolution or projection justifies a backward-compatible panel binding.

**Alternatives considered.** Reusing the viewer's room connection from a plugin duplicates presence and access decisions. Sending screen pixels confuses devices, panes and zoom. Drawing two toolbars also duplicates keyboard handling.

## 6. Preserve production tools and isolate mutable state

**Decision.** Reuse the current tools in the standard panel slots. Share production glyphs and change signs. Scope styles, definitions, handlers, camera, filters, workers and pending work to an instance and input generation.

**Rationale.** The [change filter rows](../../packages/maxitor-panel/src/compare/changes.ts) and [production signs](../../packages/maxitor-tokens/status-disks.js) cover absent statuses too. Record any existing filter that hides such a sign in the phase 1 inventory. Its correction under FR-003 requires explicit visual review. Identical labels and endpoint pairs cannot identify a relationship. A late worker can finish after two inputs used the same IDs.

**Alternatives considered.** Consumer-configurable tool sets would create divergent products. Module singletons or a revision-only cache can cross access boundaries. A new icon set would change the reference.

## 7. Package each plugin with its chosen library

**Decision.** Give the library an exact version and a deterministic digest. Stage the selected release inside each plugin's frontend. Verify the contents against trusted pins before catalog entry and again from the built wheel. Reuse the approved npm list and existing offline frontend build.

**Rationale.** [Frontend validation](../../packages/maxitor/maxitor-core/maxitor/core/plugins/frontend_build.py) and [the builder](../../packages/maxitor/maxitor-core/maxitor/core/plugins/frontend_builder.py) control local dependencies and run the build directly. [The lock inventory](../../scripts/make_npm_list.py) must include explicit reviewed dependencies. [Maxitor packaging](../../packages/maxitor/hatch_build.py), [the viewer image](../../packages/maxitor/maxitor-web/Dockerfile) and [publishing](../../.github/workflows/publish.yml) need clean-input tests. A successful workspace build alone proves little about a distributed wheel.

**Alternatives considered.** A floating registry dependency, extra privileged namespace, checkout symlink or install hook would bypass reproducibility or fail on the stand. A shared runtime would tie the consumers' upgrade schedules together.

## 8. Compare library versions at build time

**Decision.** Use the [two demo offers](contracts/fixtures.md#demo-package-identity) for manual installation checks. Run the [library comparison](contracts/delivery.md#independent-library-builds) separately with the same example sources. Rebuild A with R2, then restore its R1 pin and rebuild it again. Keep B's R1 output for every comparison.

**Rationale.** Each plugin bundles its own drawing code. Checking the release loaded in the browser and the rendered example reveals an incorrect pin or a stale bundle. The unmodified B output demonstrates that adopting the fix in A requires no rebuild of B.

## 9. Keep every timing visible

**Decision.** Archive raw production traces before extraction. Repeat the untouched reference alongside the candidate in each of five matched pairs per condition. Apply the [agreed operation budgets](contracts/verification.md#operation-budgets) to unrounded medians independently. Preserve previously achieved thresholds on the 30-copy map and the single ERD stress input targeting 1,000 tables.

**Rationale.** The [measurement scripts](../../packages/maxitor/maxitor-web/client/scripts) and [earlier measurements](../071-erd-frames-folding/measurements.md) have useful scenarios. Small timing differences vary between runs. Compare the same action in both builds and retain the complete distribution. The [existing issues](https://github.com/bystrovmaxim/gnomon/issues/87) need both reference and candidate measurements, including the observer.

**Alternatives considered.** Averages across operations, rounded values, warm runs replacing cold runs and a general tolerance can hide a slowdown. Use the [verification contract](contracts/verification.md) for missing data and failed conditions.
