# Shared diagrams in the viewer and installed plugins

[Specification](spec.md) · [Checks](contracts/verification.md) · [Run locally](quickstart.md) · [All paired measurements](measurements.csv)

**Phase 5 completed with a performance exception on 2026-12-18.** The maintainer accepted the seven SC-006 misses for the measured large map and 1,020-table ERD in this build. The timing verdict still reports all seven failures. The budgets and prior targets stay in force for future comparisons. The browser comparison found timing-dependent initial camera positions in both versions. The two installed test plugins passed the collaboration and reuse checks.

## Viewer comparison · SC-001

The [original viewer](reference.md) used revision `fa21a9d1`. The candidate used the rendering code at `d710af49`. Chromium, Firefox and WebKit each opened 19 routes at 1600 × 900 and 375 × 812 in four modes. The 456 cases include all five diagram families and both groupings of all five ERD layouts. Each case exercised the original address and data source. The recorder captured 843 full screenshots and checked object identities, fields, graph endpoints, labels, controls, change steps, saved addresses and read traces separately.

The first comparison required review in every engine. It retained all 197 changed records and 139 changed images. The other 704 images match the original byte for byte.

| First capture | Records | Images | Review |
| --- | ---: | ---: | --- |
| Change filters | 126 | 126 | Empty statuses keep their signs under FR-003. |
| Change filters and ERD labels | 3 | 3 | The SVG records differ in the timing of the edge label badges. Endpoints and edge paths match. |
| Use case domain headings | 51 | 0 | The existing headings now expose expand and collapse actions to the mouse and keyboard. |
| Repeated requests | 6 | 0 | Request counts changed. The set of methods, addresses and response statuses remained the same. |
| Cache validation | 2 | 0 | Firefox revalidated map overviews in split view. |
| Map comparison during motion | 2 | 6 | The first capture samples the moving camera 400 ms into a 750 ms transition. Intermediate area requests can differ. |
| Three saved links | 6 | 3 | The camera and the restored address each produced a record. |
| Phone Events split view | 1 | 1 | Firefox placed the same objects at different screen coordinates. |

For the 129 images involving change filters, the pixel comparison covered both panes and the full canvas. Every differing pixel fell within the horizontal extent of one of the filter panels. The review kept the original PNGs, pixel differences and SVG records. No part of the screenshot was masked.

### Map motion

In five of the six comparisons, pausing Playwright's clock before **Next**, advancing 1,500 ms and allowing the pending area reads to finish gave identical final screenshots. In desktop Firefox the camera and selected action already matched, but three additional areas loaded in the original during motion. Those requests changed the cross-area lines present in the final picture. A second replay advanced the same transition in 16 ms increments, allowing 30 ms per increment for I/O. Both builds then read the same four areas and produced the same image, SHA-256 `2677a278260ee50da3e8a61cc7d643f1040f0fdd7886c4c234991d5068a78382`. This result explains the different captures. It does not guarantee identical intermediate images on an arbitrary network.

### Camera and link checks

The first phone Events capture in Firefox showed about 40% zoom on the original and 75% on the candidate. A second comparison reproduced the two values. The [Events canvas](../../packages/gnomon-graph-viewer/src/events/EventsExplorer.tsx) sets a minimum starting zoom of 75% on tall layers. The initial [resize notification](../../packages/gnomon-graph-viewer/src/erd/hooks/useSvgPanZoom.ts) can fit the drawing once more. This ordering also affects saved addresses.

We opened a fresh context three times per build and browser, then controlled the delivery order separately. The two controlled runs delay either WebAssembly startup or the initial resize callback. They are diagnostic runs only. The matched runs used the same source, pane, CSS dimensions and saved address.

| Case at 375 × 812 | Resize handled before layout, both builds | Initial resize handled after layout, both builds |
| --- | --- | --- |
| Firefox, Events split | 75% | 39.607% |
| WebKit, Actions link with zoom 0.185 and centre (94.83, 1770.4) | The saved view returned | A fit replaced the centre with (151, 1856.73) |

In the three ordinary WebKit opens of the same saved link per build, all six restored it. The extra resize can still override a restored view on both builds. The original Chromium phone Events and WebKit desktop Actions captures also showed this issue. The candidate restored those two links. In a settled replay both builds restored them with identical images. **Fit to window** gave the same camera on every corresponding phone check. The initial framing remains sensitive to callback order. No viewer or room code was changed to force a particular order.

## Installed plugins · SC-002 through SC-005

[Diagrams A and B 1.0.5](plugin-check.md) use the same renderer 1.0.7. The browser tests run on the local demo with a separate test organization. They leave the two user installations in place.

| Check | Result |
| --- | --- |
| SC-002 · Follow | Both plugins passed a three-person exercise across all five families. It included split panes, a phone, independent exploration, return, access loss, reconnect and Stop. The following tab remained read-only. |
| SC-003 · Reuse | Ten journeys returned 214 successful reads with 40 distinct response digests. Zero requests reached the standalone viewer. Each plugin passed 42 toolbar comparisons. The [access checks](plugin-check.md) cover restricted revisions, nonmembers and former members. |
| SC-004 · Isolation | After 20 cycles the active worker and observer counts returned to the original zero and four respectively. [The plugin checks](plugin-check.md) cover recovery and the second region. |
| SC-005 · Package versions | [Twelve page opens](delivery.md) verified R1 → R2 → R1 in A across both graph revisions. B kept its single R1 build. Tampering with the worker failed the integrity check. |

### Motion on two screens

The [motion check](../../tests/shared_diagrams/browser/motion.ts) tracked the same lifecycle object in a 1390 px leader viewport and a 1050 px follower viewport. Pointer coordinates use the object's own bounds. Camera displacement uses the origin of the drawing surface on each screen. A viewport centre would introduce a false 170 px discrepancy here.

| Plugin | Leader pointer inputs | Visible follower positions | Time from matching input to display | Leader and follower camera positions |
| --- | ---: | ---: | ---: | ---: |
| A | 32 | 12 | 70.6–154.5 ms | 25 and 12 |
| B | 32 | 12 | 54.4–138.0 ms | 25 and 12 |

Maximum spatial error across the two checks was below 0.00005 CSS px for both the pointer and the camera. The final camera also matched. The observer displays a subset of the input positions. This check measures spatial accuracy on that object. The paired viewer measurements below cover visible delays and frame intervals for each family.

## Performance · SC-006

**135 of 142 metrics passed.** Six exceeded their [agreed budgets](contracts/verification.md#operation-budgets). One further metric missed a protected absolute target. All 32 Follow metrics passed. All six ERD configurations opened with 1,020 tables on the first and cached visits. Both sides of every large Follow session had all 1,020 tables.

The [measurement table](measurements.csv) retains all 1,420 values at the precision recorded by Chromium. For each row it includes the two medians, the increase, the allowance, the old limit where one exists and separate flags for misses and the final decision. Flags use 1 for true and 0 for false. Columns 1 through 5 name the pair. The candidate ran first in pairs 2 and 4. Each median is the third of the five sorted values for one build. The summary below rounds only for display. Values are in milliseconds.

| Operation | Original | Extracted | Increase | Allowed increase |
| --- | ---: | ---: | ---: | ---: |
| Cold map preparation | 135,860.9 | 138,287.4 | 2,426.5 | 2,000 |
| Dot left to right, cached first picture | 2,410 | 2,599 | 189 | 100 |
| Dot left to right, longest interaction pause | 595 | 621 | 26 | 16.7 |
| Neato, longest interaction pause | 575 | 594 | 19 | 16.7 |
| FDP, first frame showing new colours | 1,362 | 1,420.7 | 58.7 | 16.7 |
| FDP, first frame showing expanded domains | 660 | 677.2 | 17.2 | 16.7 |

The additional failure was the mean interval between frames while panning the map. The initial [frozen capture](reference.json) reached 16.663934 ms. The paired original reached 16.667039 ms and the candidate 16.669832 ms. The increase of 0.002793 ms is within the 2 ms budget. Both paired values exceed the previously met 1,000/60 ms target. The worst frame during pan went from 18.8 to 22.7 ms, within its own budget and the old 100 ms ceiling.

Across all operations, 63 medians decreased, three were equal and 76 increased. The old zero-increase rule would reject all 76. We kept the 70 increases within budget in the report as well. Faster operations give no credit elsewhere.

### Where the time went

- On the 55,261-node map the median end of the final overview request moved from 135,639.1 to 138,067.2 ms. From that response to the first frame, the medians were 221.8 and 224.8 ms. Both builds used the same server with private caches. The cached map opened in 295.5 and 305.9 ms respectively. Both transferred 27,261 bytes for the overview.
- On Dot left to right the first domains request started at approximately 80, 59, 59, 60 and 81 ms in the original and 60, 225, 228, 59 and 60 ms in the candidate. The two late requests took about 7 ms each. The fifth candidate picture took 3,267.5 ms even with an early request. All five values remain in the median calculation.
- In all ten runs of each of Dot left to right and Neato the longest interaction pause occurred while expanding all the domains. Time to the settled layout rose by 1.6 and 17.9 ms respectively. The pause and the end of layout are measured separately.
- Both builds use the same ERD worker, SHA-256 `c0ab34d5aa71f5985980d1a8934f34d08b7f8a33addf896bbabcdac8d5840eb8`. [FDP lays the graph out again on paint](../../packages/gnomon-graph-viewer/src/lib/erdLayout.ts). The first visible response took longer. The completed repaint fell from 1,821.1 to 1,776.4 ms.
- In the large Follow session the first visible response to one fold went from 83.8 to 86.2 ms. The worst interval during follower pan went from 36.3 to 35.4 ms and during zoom from 267.7 to 265.5 ms. A single fold avoids the known message size limit of a bulk fold in a room, recorded in [the original protocol](reference.md#measurement-order).

### Existing gaps

The 12 absolute misses in the frozen run remain visible in the [raw table](measurements.csv). Eleven persist in both paired builds. They concern cold preparation, cold and warm opening pauses and mean zoom on the map, plus opening and interaction pauses, hover, the worst zoom frame, fold and unfold response and the filter settling time on the default ERD. The map's near Entity filter improved from 57.2 to 41.3 ms, meeting the 50 ms limit. Existing ERD problems remain tracked under [#87](https://github.com/bystrovmaxim/gnomon/issues/87). The new comparison still checks their relative budgets.

### Additional diagnostics

These traces use the same production artifacts. They isolate stages of the affected operations. None replaces a sample in the five pairs.

On three further warm opens per build, Chromium received the HTML within 2 ms. One navigation per build waited until about 211 ms to start reading the cached client assets. The others started at 35–43 ms. In the two late navigations the first domains request started at 238 and 237 ms respectively. It preceded the sidebar request on both builds. The extra wait was already present before the application scripts loaded.

We traced two additional FDP repaints per build on the same 1,020 tables. The following timestamps are milliseconds since the paint click, rounded for display.

| Build and sample | Sent to worker | Worker answered | SVG insertion started | SVG insertion ended | First changed frame | Settled |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Original 1 | 35 | 1,200 | 1,206 | 1,382 | 1,523 | 1,829 |
| Original 2 | 43 | 1,268 | 1,273 | 1,447 | 1,576 | 1,894 |
| Extracted 1 | 34 | 1,153 | 1,158 | 1,328 | 1,458 | 1,777 |
| Extracted 2 | 32 | 1,127 | 1,132 | 1,305 | 1,438 | 1,755 |

Most elapsed time in each trace was spent waiting for the layout worker. The original and candidate use the same worker binary. The additional timings do not reproduce a consistent extra cost in the extracted build. The official failures remain on record. The first area to investigate for the two interaction pauses is the main-thread work that places the expanded SVG, common to both layouts.

## Evidence and reproducibility

The [runner](../../tests/shared_diagrams/check-diagrams.py) keeps the complete traces outside Git. The original production build is `4b1da0231f34`, the candidate is `0b93a5e97475`. They shared the [reference conditions](reference.md#locked-protocol), generated files, server implementation and measurement probes. Chromium visual evidence comes from the phase 4 production comparison on the same drawing source. Firefox and WebKit used the final source. All comparisons used the frozen phase 1 evidence.

The Mac switched to battery while measuring the candidate in pair 4. The post-run environment check rejected that run. Its files remain in `interrupted/4-candidate`. After AC power returned, the recovery script verified the protocol SHA-256, both production trees, probes, server and inputs. It copied the six complete runs from pairs 1–3 unchanged and ran pairs 4–5 in their original order on the same artifacts. The interrupted series produced no final verdict. We reconstructed the former zero-allowance calculation on the complete series and used `assess` to apply the agreed budgets to exactly those values.

```sh
python tests/shared_diagrams/check-diagrams.py assess --samples "$MEASUREMENTS" --out "$(mktemp -d)"
```

The command compared 142 operations, reported six over budget and one lost target and returned status 1. The following paths are relative to the local issue 145 evidence directory.

| Artifact | SHA-256 |
| --- | --- |
| `controls-03c16d9a/viewer5/comparison.json` | `89cb576410272d41fbafb9d6af4bf3e6a340189848660e81c00c2a061068a5d1` |
| `verify-d710af49/browsers/comparison.json` | `0f747ac164fb36772a4b2d26cbdd73146ed5bed183d43eff76b31b87d4dd92b2` |
| `verify-d710af49/review.json` | `0215d646a08020c72bbbab4c75bfe54685a8d66d3263d86e4f26a8f68d0772ea` |
| `verify-d710af49/replay.json` | `2f2248658271486c05a8814137b97e290d9e1c3a84bc2279b59b917b585536fc` |
| `verify-d710af49/timing/protocol.json` | `bccff6b2445146b134b77196a4a8a92170a784e4eb31be4bf6518b0c2c818e32` |
| `verify-d710af49/timing/verdict.json` | `61cd997bba2472581700210c5354076363be16410409287d963888cd113e19e4` |
| `verify-d710af49/agreed/verdict.json` | `ee1ede8831fad8ac10ec75c4b0f517e0f49f31477daf6be3372a00c2e9600d41` |

The [parity tests](../../tests/shared_diagrams/test_parity.py), [verdict tests](../../tests/shared_diagrams/test_measurements.py) and [check runner tests](../../tests/scripts/test_check_run.py) passed all 87 cases locally. Rounding away a small breach caused only the boundary test to fail. Ignoring an additional captured property caused only its comparison test to fail. The restored checks passed. Ruff and the TypeScript check for the plugin browser scenarios passed. The existing CI test group selects the automated checks. Browser motion and machine-specific timings remain local.

## Distributed guide and examples

**Phase 6 · SC-007 passed on 2026-12-18.** We used a clean local clone of `e928afc1` outside the working tree, the pinned AOA sources, locked Python and npm dependencies and the phase 6 guide and checks. The [walkthrough](quickstart.md#6-verify-the-published-guide-and-examples) uses Node 22.23.1, npm 11.11.1 and Python 3.12.4. The [package guide](../../packages/gnomon-graph-viewer/docs/setup.md) lists the remaining prerequisites.

| Check | Observed result |
| --- | --- |
| Public entries | The TypeScript compiler found 70 names at the root, 18 in panel and 10 in workspace. The [API reference](../../packages/gnomon-graph-viewer/docs/api.md) covers all 87 distinct names, including the type-only exports. The internal source wildcard is documented separately. |
| Documentation tests | Five passed. All 14 reader operations and results, 27 setting defaults, six expected outcomes and the invitation extension walkthrough were checked. All 74 internal links resolved. |
| Distributed examples | The guide runner unpacked the npm archive outside the clone. TypeScript passed. Vitest passed the six examples and seven lifecycle and region tests against the packed sources. The fixture came from the same captured data as A and B. The locked development dependencies and the two existing test files came from the clean checkout. |
| Installation and drawing | The local Chromium run installed the two reviewed 1.0.5 packages separately and together through the marketplace in fresh organizations. All ten journeys passed with 212 successful reads and zero requests to the viewer. Both packages passed navigation, fit, pinch, retry and restricted reads. |
| Follow and resizing | Both plugins passed the three-reader checks, including phone and split views, loss of access, reconnect and Stop. Of 32 input positions each, followers saw 14 in A and 13 in B. The maximum sampled pointer error was below 0.000031 CSS pixels and pan error below 0.000046 CSS pixels. These are spatial errors on delivered samples. The transport combined intermediate positions. |
| Two regions | All 20 cycles returned to zero active workers and four resize observers. No stale read replaced the current diagram. |
| Independent build and restore | A used 1.0.7 → 1.0.8 → 1.0.7 while B kept one 1.0.7 build. All twelve images matched the corresponding revision in the [earlier build comparison](delivery.md#what-the-pages-drew). The SHA-256 of this run's comparison.json was `38273bd52c53b871a498a5e49ca29fc558a789f7364d40909d2bcedd57a350fe`. |

The jsdom examples isolate Maxitor's shell. The installed tests used the real shell and local mail on the existing loopback stand. Each browser command created disposable organizations and used temporary profiles. The user's existing two plugin installations stayed in place.

In the disposable clone we removed the name `createRegion`, removed the LR default, broke a camera link, changed the expected map area count and changed the reader name in the extension walkthrough, one edit at a time. Each edit failed its own test while the other four passed. Disabling selection clearing in the interaction example separately failed one Vitest case and left the other twelve passing. We restored the example. The full guide command with the original sources ended with `Guide verified`.

The examples live in `docs/examples`, already included in the package. The renderer source, contract, release digest and external pins still match the phase 5 build. The seven SC-006 exceptions above remain recorded.

## Release checks

**Phase 7 · 2026-12-18.** The version check against `fa21a9d1` identified three missing increases. The proposed tree passed the version rules from the same version-gate revision used by CI. The repository root opts out of a bump.

| Level | Base | Prepared release |
| --- | --- | --- |
| Maxitor | 4.23.0 | 4.24.0 |
| Viewer component | 1.30.0 | 1.31.0 |
| Core web component | 1.22.0 | 1.22.1 |
| Panel | 0.17.1 | 0.18.0 |
| Tokens | 0.5.2 | 0.6.0 |
| Drawing library | New | 1.0.7, contract 1 |
| Diagrams A and B, each package and its web component | New | 1.0.5, passport 5, SDK 2 |
| Concept model carried on the branch | 0.3.0 | 0.4.0 |

### Release inputs

- The [graph configuration](../../graph-builder.toml) reproduced all ten saved service graphs. No rewrite was necessary. AOA stayed at `5036ae06`. The [two graph revisions](contracts/fixtures.md#fixed-input) and their prepared example data stayed fixed.
- The Python lock resolved 99 packages. All five npm projects installed from their locks. The reviewed renderer and plugin locks retain the original 0.5.2 metadata for local token links. Each clean install resolved tokens 0.6.0. The panel resolved to 0.18.0 where required. Only the tokens version metadata and release notes changed after the UI checks.
- The production Vite and Next builds completed. Installing library development dependencies beside the viewer had bundled Close and ExpandMore twice and added 222 bytes to the main JavaScript file. Sharing the MUI icon package in the [Vite config](../../packages/maxitor/maxitor-web/client/vite.config.ts) removed the duplicate. With and without the development dependencies, all six output files matched the original measured files after replacing only the randomized build identifier and generated asset filenames. The CSS and ERD worker matched byte for byte without replacements.
- All 23 graph and distribution checks passed. An isolated local admission run exercised the 4.24.0 wheel on a fresh installation and an upgrade from 4.22.0. Its 13 CLI checks passed. The version tests now read the actual current wheel version and retain the separate 4.22.0 baseline.

### Acceptance evidence

| Criterion | Release match |
| --- | --- |
| SC-001 · Existing viewer | The three-browser comparison above covers the same drawing output. The release build and a build with the library's development dependencies both reproduced it. |
| SC-002 · Follow | The two installed plugins and the panel implementation are unchanged since the three-reader run. See [the motion results](#motion-on-two-screens). |
| SC-003 · Reuse | Rebuilding each plugin directly produced the reviewed wheel digest below. Both use the same verified 1.0.7 sources, controls and worker. |
| SC-004 · Isolation | The tested region and cleanup code is unchanged. The [20-cycle run](#distributed-guide-and-examples) returned to its original worker and observer counts. |
| SC-005 · Independent builds | The [build comparison](delivery.md) used the same R1 pins. Each wheel rebuilt from a source distribution had the same 209 paths as its direct build. Only the order of lines in the wheel's RECORD differed. The reviewed digests apply to the direct builds. |
| SC-006 · Performance | The original measurements and the maintainer's exception remain specific to `0b93a5e97475`. Production output `85b6c8f036bc` and development-dependency output `45a6f406c838` matched its executable content as described above. No new timing claim or change to the seven recorded failures. |
| SC-007 · Guide | The [published examples](../../packages/gnomon-graph-viewer/docs/setup.md#expected-results), API, reader and walkthrough code are unchanged. The setup guide records the final host versions. |

| Reviewed input | SHA-256 |
| --- | --- |
| Renderer 1.0.7 in the viewer, A and B | `7414cc7039bfd36aaba7498a479b08c3ab4a01ee01309b8170f7c8ee84ded3a0` |
| Diagrams A 1.0.5 | `80edc7e2e66f327c6142e33b5e0d71674d983e5486e9a03236e4ff1754bf121a` |
| Diagrams B 1.0.5 | `38e85cb19e728432f8602a3f2f1a7434507ec34e5d7d55debb7033c85b55d814` |
