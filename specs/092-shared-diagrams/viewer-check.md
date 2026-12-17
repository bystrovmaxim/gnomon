# Phase 2 · Viewer extraction check

[Run guide](quickstart.md#2-check-the-existing-viewer) · [Reference](reference.md) · [Adding a diagram family](../../packages/gnomon-graph-viewer/docs/adding-a-diagram.md)

The phase 1 commit `1628eae8` records the production reference at `fa21a9d1`. The viewer now uses `gnomon-graph-viewer` 1.0.0, contract 1, with source digest `49b8e0239bd460ce3f9d7798446ce997f265b16a369d0c2800f251df144da327`. The host still owns graph access, the URL, page settings, rooms and history. No example plugins were installed for these checks.

## What changed

The workspace previously chose a separate renderer for each kind of selection. It now supplies one `Diagram` per visible pane with a scoped input and the viewer's authorized reader. For example, opening the invitation status link selects `lifecycle_fsm` for `maxitor.core.entities.InvitationCoreEntity:lifecycle:status`. Both Dot directions show the transition from `sent` to `accepted`. The controlled change fixture counts one added transition, one changed state and no removals. The entry and exit arrows do not affect the counts.

The viewer and panel share the production change rows through the tokens package. The live ERD page keeps one worker across changes of the active phone pane. The map still loads Sigma on demand. Its camera determines which areas the viewer requests.

## Checks on 2026-12-17

| Check | Result |
| --- | --- |
| TypeScript, package and client | Passed, including the client from the Maxitor source distribution |
| Package, affected client suites and panel comparison tests | 570, 392 and 6 passed |
| Packaging, reference, naming and rooms tests | 91 passed |
| ERD probes and status disks | Nine probes and the shared disk check passed |
| Fault injection in an isolated package copy | Made a silent selection command emit a clear. Only the command test failed. The other 569 passed. With the original source all 570 passed. |
| Clean Vite, Docker client stage and offline installation from the source distribution | Built successfully. The browser observed the packaged ERD worker. Vite still warns about large chunks. |
| Incremental Chromium checks | 152 distinct journeys across the five families, all ten ERD combinations, four modes and both widths. No uncaught page errors. |
| Final focused Chromium comparison | 48 journeys, 322 files, 106 screenshots, 93 byte-identical images. All saved-link checks passed. |

## Review of the focused comparison

The strict comparison returned exit code 1 for review. The original captures and thresholds remain unchanged. All 13 changed records and 13 changed images are accounted for below.

| Evidence | Result |
| --- | --- |
| Ten ERD and events records and their ten images | FR-003 keeps absent change kinds visible. The ERD adds the missing Removed row. Split events adds the missing Added and Removed rows across its two panes. The only changed record keys were `tools` and `signs`. The objects, counts, positions and saved addresses match. |
| Desktop map, revision B, near | The zoom control differs at 20 pixels by at most one channel value. The recorded view and objects match. |
| Two split map traces | Six repeated requests disappeared on desktop and three on the phone. The distinct methods, paths and statuses match. A superseded mount no longer reads through the current source. |
| Phone map Diff trace and both Next images | The phone requested the intermediate level 2 area `(outside)` once more during the 750 ms camera movement. Capturing a moving camera also changed which edges had arrived. A separate synchronized playback compared the two builds at the same frames and reached identical images and area request sets on both screens. |

For the supplemental playback install Playwright's clock before loading the page. Pause it just before Next, run 1,500 ms of frames and resume. Wait 1,600 ms for the area reads. Use the same preparation of revision B for both builds. The resulting sets contain seven area reads at 1600 px and two at 375 px. The SHA-256 values of the final PNGs match in each pair.

| Width | Both builds |
| --- | --- |
| 1600 | `f796e6fcf15c600915e9e62cdcb52ff6e8924eea83c83c48e17011218cfa0ceb` |
| 375 | `2d5662148368d3fcbf194d0dd6d82db49824e1e156e0e0692e1d0bcc3337b527` |

Local evidence is beside the phase 1 reference in the issue 145 artifact directory. The focused report is `viewer-phase2-20261217-b/comparison.json` (SHA-256 `85ab33a8adbc677620332d148466dcc56999e1f80ba05b1eae1818e48eaa8be6`). The file-by-file review and image hashes are in `viewer-phase2-20261217-review/review.json` (SHA-256 `276e6c4c3d1bef64ff75f73708b7af8b2aab000c7be185fd7093bf578b6a2cea`). That directory also holds the incremental captures, logs, fault injection result and synchronized map evidence.

The full three-engine comparison, measured performance and release decision belong to phase 5. This focused check makes no speed claim.
