# Current viewer reference

[Run guide](quickstart.md) · [Verification](contracts/verification.md) · [Graph inputs](contracts/fixtures.md#fixed-input)

## Viewer inventory

The baseline is the production viewer at `fa21a9d12b94da10728a43197df5d06fb941beff`. The first two entries in the [fixture contract](contracts/fixtures.md#fixed-input) name A and B. Use the original Git blobs. A separate in-memory test renames the invitation with the same ID.

[DiagramWorkspacePage](../../packages/maxitor/maxitor-web/client/src/components/pages/DiagramWorkspacePage/DiagramWorkspacePage.tsx) resolves the [address](../../packages/maxitor/maxitor-web/client/src/lib/urlState.ts). Preserve `source` for a service, or `history` and `b` for one revision. Add `a` and `mode=diff` or `mode=split` for comparison. Keep the [view settings](../../packages/maxitor/maxitor-web/client/src/lib/viewUrl.ts), including `zoom` and `at`, across reload. On a phone the split view initially shows B and the A/B switch reveals A. Desktop draws both panes.

| Family and saved view | Existing reads below `/api/v1/` | Behavior to compare |
| --- | --- | --- |
| `full-graph` | `map/overview`, then `map/area` at the requested level, `map/changes` | OrganizationDomain, Sigma positions and zoom thresholds, return, area and node filters, progressive labels and step order |
| `domain-erd` with or without `domain` | `list-domains`, `list-entity-kinds`, `list-entities` | Logical and physical grouping, each in Dot LR, Dot TB, Neato, FDP and Circo. Check frame folds, copies, paint and the invited_by, accepted_user and decided_by ports to UserCoreEntity. |
| `use-case` with `domain`, `use-case-all` | `use-case-diagram` in both routes, with the selected domain applied in the browser | AccountRole, AcceptInvitationAction, direction, boundary, one hop and four layouts |
| `lifecycle-fsm` with `node` and `host` | `lifecycle-finite-automaton` | Invitation status, initial and final marks, sent → accepted, both Dot directions, labels and filters |
| `events` with `domain`, `events-all` | `events-explorer` | Domain, event and action roots, method ports, holds and emits, counts and expansion. Events have no change stepper. |

The viewer owns `/api/history/open`, `/api/history/versions`, `/api/sidebar`, `graph-fingerprint`, `compare`, `compare-element`, `compare/changed-inside` and `element-card` reads where applicable. Keep each pane's origin. A missing change kind retains its sign and zero count. Preserve original labels, nodes, endpoints and geometry independently of screenshots.

The old [large ERD measurements](../071-erd-frames-folding/measurements.md) report long main-thread tasks, hover and zoom misses tracked in [#87](https://github.com/bystrovmaxim/gnomon/issues/87). Keep each new miss visible. Those measurements used different inputs and cannot substitute for this run.

## Stress inputs

Use Node 22 in the archived client. The input `../graph.json` is B, SHA-256 `cffe71915d9550c1d742349ae2ae95bd83f1ec5016de98c706357988a5aa5e77`. It has 34 tables. The single large ERD target is 1,000 tables. Thirty complete copies produce 1,020 tables. Use this drawing for both completeness and responsiveness. The two map files below are synthetic. Their names are independent of the historical A and B.

```sh
node scripts/generate-large-graph.ts ../graph.json "$DIAGRAM_EVIDENCE/inputs" 30
node scripts/generate-large-graph.ts ../graph.json "$DIAGRAM_EVIDENCE/inputs" --tables=1000
```

| File | Copies | Nodes | Edges | Tables | Bytes | SHA-256 |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| a.json | 30 | 55261 | 78990 | 1020 | 47656690 | `18d2f68612edda36f389b3d586e4905e539d610f5278cb0828a9b7d670de6854` |
| b.json | 30 | 55260 | 78989 | 1020 | 47655830 | `657b1930a1c04c8ed07f6df795e42b374c94ad7645571351d33d159745de4e37` |
| tables-1000.json | 30 | 55261 | 78990 | 1020 | 47656690 | `18d2f68612edda36f389b3d586e4905e539d610f5278cb0828a9b7d670de6854` |

## Locked protocol

Use this computer (Mac15,10, Apple M3 Max, 36 GiB, macOS 26.6.2 build 25G83, AC power, power mode 0). Node 22.23.1, Python 3.12.4, Graphviz 16.1.0, Playwright 1.64.1. Keep OS fonts and the production assets fixed. Check the canvas fingerprint of Arial, Roboto, system-ui and monospace in each engine against [reference.json](reference.json) before taking a sample.

Run Chromium 156.0.8078.4 with `--use-angle=metal --ignore-gpu-blocklist`, Firefox 157.0 and WebKit 27.2 headless. Use en-US, UTC, light, device scale 1, default browser motion and no extensions. Start a new context per visual case. Use 1600 × 900 and 375 × 812. Close the phone drawer with its button. Capture the full viewport with no masks after the pane hashes, fonts and camera have settled. Save the API read order, payloads by digest, layout hashes, SVG geometry, labels, distinct ports, changes list and saved link separately. Exercise all four states (A, B, Diff, split), including the phone switch, in each of the 19 routes and layouts. Check the filtered step order separately.

### Measurement order

Run timing alone, in Chromium at 1600 × 900. Both tabs of a room use that same viewport on this machine, separate contexts and loopback with no throttling. Start with an empty private server cache. Serve the generated files on a separate loopback port. Use a new browser per condition. Run map, then logical ERD with 1,020 tables in Dot LR, Dot TB, Neato, FDP and Circo, Dot LR without boundaries, then the two room sessions. Keep all other defaults. Keep the first navigation and the repeat in the same context. Only the repeat contributes the warm picture. Warm the graph once per URL. Run screenshots separately from the timings. Power is a timing condition. A visual case requires the same engine, fonts, viewport, device scale, settings, source and rendering build.

The first timing run started on battery and the machine switched to AC during the separate browser checks. The host check rejected the run. Keep those timing files outside the accepted set. Repeat the measurements on AC with the same production asset hashes. Both timed-out browser cases were replayed on the same production build. The retained ERD operations and their inputs were frozen before measurement. Narrowing the scope to a single size kept those measurements intact.

All times are milliseconds. Retain browser samples before rounding. Clock readings are relative to each document's time origin. Translate the leader input to the follower's timeline with the difference between those origins. Each condition contributes one value per metric for one run. The first capture establishes the reference. The five alternating pairs and their medians come in phase 5.

| Operation | Statistic per run |
| --- | --- |
| Open | First animation frame with a laid out canvas or table header, measured from navigation start. Record the full table and frame count. Maximum Long Tasks duration while opening, zero if none. |
| Map | First preparation including layout. Separate cached picture and encoded overview bytes. Keep the sequence of area requests and the longest resource duration for detail. Repeat the original near Entity and Action off/on and far Entity off/on clicks, each through the second frame. |
| Movement | Existing zoom wheel (40 steps on map, 30 elsewhere), then pan (60 steps). First visible camera change and worst consecutive frame interval during each gesture. Also report mean frame interval on the map. |
| ERD | The original hover after intent through the second frame. Paint by Kinds, fold all, unfold all and turn off Enumeration (the first kind, as in the current probe). Omit the two folds with frames off. Record each click to the first changed drawing frame and to the placed layout hash separately. Maximum interaction long task. |
| Follow | Use the real room with graph B for all five families including the single-domain ERD. Repeat on the 1,020-table ERD including paint, fold and unfold of the OrganizationDomain0 frame and the Enumeration filter. First changed drawing frame after leader input. For zoom and pan separately use the maximum gap between successive frames with visible movement. On the small lifecycle and event views zoom out six steps before starting to avoid the upper zoom stop. Fit the drawing after the gesture before the original final camera and ink tests. Fewer than two moving frames or any missing matching frame invalidates the run. |

Preflight exposed a room limit on the 1,020-table graph. Collapse all generated a list larger than the 4,096-byte message limit in [protocol.ts](../../packages/maxitor/maxitor-web/client/src/rooms/protocol.ts). The leader disconnected and rejoined. The follower had zero visible changes in 3,581 frames during the 60 s observation. This attempt is incomplete. Keep the bulk fold in the single viewer, and time one identifiable domain and its folded box in Follow.

Compare each metric only with the corresponding condition. Earlier limits apply to the map and the default 1,020-table ERD. Require all layouts to draw the complete model and respond to the measured operations. Record raw times for each. Retain every unsuccessful run separately and identify its cause before repeating it.
