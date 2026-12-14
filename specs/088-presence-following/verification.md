# Presence and following verification

## Phase 7, 12 December 2026

Local worktree on `feature/issue-76-presence-following`, based on `f4f5dfd6`. The main demo uses Notes 0.16.0. The installed Notes comparison ran on 0.17.0 in the isolated QA organization on port 3076.

### Privacy and browser behavior

The adapter tests open seven authenticated sockets. Before the split each of A–D receives the other three pointers, E and F receive each other, and G receives zero positions. When B stops following C, A/B and C/D receive positions only within their new pairs. The second tab of a follower receives zero positions even on the same authorized page. Sending movement there leaves the leader’s socket empty. Switching the root’s active tab retires its old subscription.

A paused writer replaces the old group batch with a reset. Revoking access to a historical administration record removes the grant. A pending record read that finishes after a split cannot deliver its sample. The phase 7 implementation expired an unchanged coordinate after ten seconds. The 14 December verification below supersedes that rule for live panes. An oversized frame closes with 4413. The isolated mutation that renewed a stationary sample failed only the idle-deadline test. Restoring the production rule passed all eleven relay tests.

Two Chrome sessions verified within-record positions in administration and in both panes of Notes Published and Users, including a 390 px follower. Desktop Organization used different zoom levels for the sender and recipient. The standalone ERD on the reference graph responded to pan, zoom and a tap that opened the UserEventChangeProfileSpecEntity card. The installed graph plugin remains part of #77. After the Docker Desktop restart, Chrome opened Ledger and Payments through the main stand’s Notes tree and showed the zoom controls on both pages. The gateway served both the draft and the published view of each item. Two signed-in sessions repeated the phone A/B pointer check on the rebuilt QA stand. T032 requires a repeat on the eventual pushed implementation.

### Capacity

One Uvicorn core worker, a production Next frontend, PostgreSQL 16 in Docker, real WebSockets through the public origin, one Chromium observer and a separate Node load generator process on the same Apple M3 Max with 36 GiB RAM. This workload moves over the live organization record. Plugin-specific access reads have different costs.

The first runs used installed Google Chrome. Each measurement followed 30 seconds of warm-up and lasted 120 seconds. Both failed the 33 ms p95 frame target on this host. Empty-page Google Chrome measured 33.4 ms p95 as well. The Playwright headless Chromium observer measured 16.7 ms on an empty page.

| Connections / movers | Movement to visible position p95 | Frame interval p95 | Unexpected disconnects | Core CPU p95 | Peak core RSS | Received payload | Peak pending senders / per-socket queue |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 100 / 100 | 90 ms | 33.4 ms | 0 | 61.0% | 104.2 MiB | 3.30 GB | 100 / 1 |
| 1,000 / 10 | 124 ms | 33.4 ms | 0 | 44.7% | 151.8 MiB | 2.03 GB | 10 / 1 |

For 100 people the clients offered 236,780 movements. The observer painted 185,697 distinct peer samples. At 1,000 people they offered 22,530 and painted 11,200. Receive bytes include all WebSocket application payloads across the consumers. Core CPU uses one logical CPU as 100%. These two runs preceded the sustained-load and admission checks.

#### Headless Chromium and sustained admission

The repeat used Playwright Chromium 156.0.8078.4 on the same host and loopback network. Before admission, 30 idle readings gave median core CPU of 0.25%, an empty outgoing queue and peak RSS of 163.4 MiB. A movement on the organization anchor uses 138 bytes of JSON for a four-digit epoch, a millisecond timestamp and coordinates of 0.25 and 0.32. The generator and browser share the host clock.

| Connections / movers | Window | Movement to visible position p95 | Frame interval p95 | Unexpected disconnects | Core CPU p95 | Peak core RSS | Received payload |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 100 / 100 | 2 min | 90 ms | 16.7 ms | 0 | 50.9% | 223.5 MiB | 3.13 GB |
| 1,000 / 10 | 2 min | 89 ms | 16.7 ms | 0 | 46.4% | 216.6 MiB | 2.60 GB |
| 1,000 / 10 | 10 min | 87 ms | 16.8 ms | 0 | 48.4% | 153.4 MiB | 12.79 GB |

In the 100-tab run the clients offered 240,326 movements, including 2,330 from the browser. The core counted 238,129 inside its sampling boundaries and coalesced 61,800 pending samples. The browser painted 175,793 distinct positions from all 99 other people. During both minutes the median total outbound queue was zero and the per-socket peak was one. The independent QA stand restarted during the beginning of this run on the same host.

The two-minute 1,000-tab run offered 24,020 movements. The core counted 23,950 inside its sampling boundaries, coalesced 9,890 pending samples and the observer painted 14,090 distinct positions. In the separate ten-minute window the corresponding counts were 120,030, 119,750, 50,500 and 69,390. All 999 simulated tabs received batches, and the observer saw all ten moving peers.

The ten-minute window retained 1,000 connected tabs in all 596 telemetry readings. Each minute had at most ten senders with a pending position. The median number of queued outbound events was zero in every minute. Across all sockets the minute-by-minute peaks were 2, 1,000, 1,000, 1,000, 1,000, 0, 0, 7, 0 and 0. Even at the highest peaks each socket held at most one event.

With the process admission limit set to 1,000, tab 1,001 showed the temporary-unavailability notice. Zoom and opening the organization editor worked while an existing follower continued receiving positions. Closing one admitted connection let the waiting tab join and display the roster without a reload. This establishes 1,000 concurrent connections under the stated mix on this machine. The configured admission limit stopped the next connection. Higher counts and 1,000 simultaneous movers were outside this measurement.

## Phase 8 — Entry points and camera alignment

The standalone graph viewer opens a room from `app/App.tsx` through `useRoomSession` and `RoomConnection`. Its socket connects to `/api/v1/rooms/{room_id}/live`. The standalone integration test opens a room as Anna and joins it as Boris. The welcome identifies Boris and preserves Anna as the creator. The organization shell uses its authenticated presence socket for core administration and installed Notes. Its header starts following and independent tabs receive no group positions. Migrated pages have no legacy entry to remove. The SDK identifies the retired navigation field and points authors to the organization header.

On the main stand, separate Yandex Browser and Chrome sessions opened Settings → Users. The automated browser check measured all six column headings against the canvas origin and measured search and table offsets from each tab. It compared coordinates and dimensions after a drag, a zoom step, and resizing the follower to 390, 860 and 1120 CSS pixels and the leader to 390, 920 and 1340. The largest observed difference was 0 CSS pixels. A 400-pixel horizontal pan moved every column. Switching the leader’s browser tab, returning to Users and stopping followed the expected route and restored local tab centring.

The previous shell on the QA stand failed the same check by 347.5 CSS pixels with a 390-pixel follower. Substituting the receiving viewport in the shared camera conversion failed the origin test alone. Omitting the new SDK guidance failed the retired room-field case alone.

On the isolated QA stand the follower received the open Users invitation dialog, its typed job title, the emptied field and the subsequent close. The preview was inert. Closing both presence sockets re-established the link without another Follow action. A two-pixel pointer movement during a click previously detached the camera. The same browser scenario now stays attached. Automated sessions use a separate organization to avoid taking over the active tab of a person testing manually.

The browser check with `--header` verified the position of the people, history and profile controls in desktop and phone layouts. It checked the leader’s own circle before Follow, during the link and after Stop. A named notice survived Stop and a page reload. Closing it and reloading kept it dismissed. Starting again produced one new notice. The desktop run also interrupted the leader’s socket.

The QA stand ran the same form check against installed Notes 0.16.0, 0.17.0 and 0.18.0. The observer saw a passive New note dialog, a 10,000-character value, an empty value and closure. It issued zero Notes mutations. An additional native dialog without plugin registration shared its subject. Password, PIN, one-time code and private prefilled text were absent from decoded frames. The Plugins case shared the public package URL, suppressed an address containing a token and followed the upload sheet. The Users case covered the history legend and camera recovery. Disabling multipart completion in an isolated process failed the preview and restricted-section regression alone.

### Window layout v1, 13 December 2026

Before the change, the new Notes geometry regression failed on the old isolated stand. The sending dialog began at 282.5 CSS px and the receiving dialog at 172.5 CSS px. The heights were 224.6875 and 211 CSS px. After the change the compared window, control and action bounds, scroll offsets and enabled states matched exactly. Chrome and Yandex were exercised on differently sized windows with installed Notes 0.16.0, 0.17.0 and 0.18.0, including a 390 px viewer, a custom sheet and a menu over a native dialog. Closing only the menu preserved the underlying field. No viewer mutation was observed. Private content, prefilled text, credentials and another record's button were absent from decoded frames.

The two-Chrome pixel run on Notes 0.16.0 reported zero differing RGB pixels in the steady 521 × 226 crop and the 195 × 80 menu. In that earlier run the empty focused editor differed at 265 pixels and the filled focused editor at 267 out of 117,746 pixels. Geometry and focus-outline checks had no tolerance. The profile invitation preserved the action row even though the recipient had no access to the sender's invitation list. The Users test restored both sockets and preserved the scroll and selection of an open invitation. Settings → Plugins, hand-over in Notes and private pointers in Users passed on the isolated stand.

The phase checks passed with 63 backend cases, 47 panel cases and 46 web cases. The core web production build and TypeScript check passed. In an isolated process, allowing one past the final control index failed only the invalid-reference case (1 failed, 26 passed). The unmodified implementation rejected it. Graph regeneration reported all five entries unchanged. On localhost:3000 the core passport returned 4.19.0 and the installed Notes 0.16.0 returned HTTP 200 for both the panel document and data of Ledger and Payments, Draft and Published. Interactive checks ran separately on port 3076.

## Return, live pointers and exact editor comparisons, 14 December 2026

The browser checks used two signed-in people in isolated QA organizations on port 3076. The local demo on port 3000 retained Notes 0.16.0. Its Users and Plugins routes and embedded panels returned HTTP 200. Ledger and Payments returned 200 for both Draft and Published, including their API reads. The demo bundle includes the updated pointer and dialog code.

### ERD reference

The reference implementations are [follow.ts](../../packages/maxitor/maxitor-web/client/src/rooms/follow.ts), [focusStore.ts](../../packages/maxitor/maxitor-web/client/src/rooms/focusStore.ts) and [PointerLayer.tsx](../../packages/maxitor/maxitor-web/client/src/rooms/PointerLayer/PointerLayer.tsx).

| Interaction | Standalone ERD | Maxitor core in this check |
|---|---|---|
| Page and view | Follow the chain to its leader. Match the page, scale and top-left scene origin when viewport dimensions are available. | Follow the selected tab across permitted pages and history. The receiving panel uses the leader's CSS translation and zoom. |
| Comparison | Each half has a separate camera. The card identifies its half. | With the camera detached, change a filter and move both sides. Return restores both. A later move on A leaves B unchanged. |
| Own movement | A personal pan stops following. Zoom alone does not stop it. | A drag or zoom detaches the camera while the link stays active. One target in the lower right returns to the latest view. |
| Attention | The diagram sends hover, tooltip, selection, card placement, active field, scroll, expanded branches, filters, legend, history range and change-list state. | The core shares authorized anchor selection, expanded navigation branches, sidebar collapse, the scale legend, ordinary panel legends, filters, cards, windows and editing previews. Custom drawing state requires a local representation in the panel. |
| Pointer | Reproject the point. Show an arrow outside the viewport, a click ripple and a way to centre on a diagram point. | The marker stays over the panel or at its edge. A permitted press draws two rings at its own point. Returning to the leader uses the dedicated button. |

The original comparison failure was a missing scope acknowledgement after a filter change. The server sent a 48 px change in A. Users stayed at y = 72 instead of 120 and installed Notes stayed at y = 308.381 instead of 356.381. The host now accepts a scoped card report from the same frame as evidence of the mounted view. Both comparison routes passed the regression without installing a new plugin.

On Users a real drag of 93 px right and 38 px up left exactly one enabled return button. The leader then moved and zoomed. The follower kept its own view until the click. The resulting camera transform matched exactly, and the next movement also arrived. Both sockets reconnected. The largest difference in the table and tab checks across nine layouts was 0 CSS px. A two-pixel click jitter did not detach the camera. A 390 px touch viewport also detached on zoom and returned successfully.

### Pointer and window checks

The Users path crossed table padding, border, heading, row, name, search, tab, an off-screen Invite button and an open dialog field. A DOM observer detected zero hides or removals through that path and 10.5 seconds at rest. Leaving the pane removed the marker. Users and Notes Published showed each pointer on its own comparison side. Record grants, stale reports and group changes are also checked at the relay.

| Desktop route | Browser pair | Full crops | Differing pixels |
|---|---|---:|---:|
| Settings → Plugins | Chrome and Chrome | 11 | 0 |
| Settings → Plugins | Yandex and Chrome | 11 | 0 |
| Notes 0.16.0 | Yandex and Chrome | 14 | 0 |
| Notes 0.17.0 | Yandex and Chrome | 14 | 0 |
| Notes 0.18.0 | Chrome and Chrome | 14 | 0 |

The 64 comparisons use all four RGBA channels at CSS pixel scale, with animations and blinking carets disabled and a common solid backing under the scrim. Each state is captured once after delivery and layout. Notes covers focus, typing, line breaks, resize, 10,000 characters, scroll, clearing, blur, a nested menu and reopening. Plugins covers the URL, validation, resize, horizontal scroll, checksum, clearing and retyping. The receiving browser sent zero mutations in these checks. Hover over the editor is verified separately. Phone runs check geometry, control state and read-only behavior.

The phase checks passed with 53 panel, 46 web and 61 backend cases. TypeScript, targeted Ruff, the production QA build and graph regeneration passed. In separate temporary copies, changing one channel of one pixel produced `changed: 1` and failed the comparison. Moving the edge by one pixel failed only the projection test (29 passed). Removing the exact camera origin failed only the shared-frame test (39 passed). No prior capacity measurement was rerun as part of these fixes.

### Core selection and navigation, 14 December 2026

The isolated stand on port 3076 ran two signed-in browser sessions on Users, Users at phone width, Notes 0.16.0, 0.17.0 and 0.18.0 and both panes of Users and Notes Published. Desktop cases included a Yandex Browser leader with a Chrome follower. The tests use real clicks on existing Users and Notes anchors. The panel legend and selected-state fixtures add plain HTML to the mounted document. The history legend and Notes branches are real controls.

- A stationary press showed both 44 px rings at the pointer's exact coordinates. The timing checks require 700 ms and 580 ms with delays of 0 and 120 ms. Reduced motion gave no animations. Right-click gave no cue. The recipient recorded zero synthetic presses and clicks.
- Dragging preserved the selection. An empty click cleared it. Each comparison half remained independent. A personal draft's identity and click never reached the follower. The relay test also covers historical grants, another tab and revoked access.
- The sidebar returned to its original expansion on Stop. An open private legend was withheld. The phone drawer closed before the notice. The browser Back action, tree links, an iframe link, a layer tab and keyboard activation gave an explanation without ending Follow. Stop restored navigation.
- The camera check recorded 0 CSS px across nine layouts, including resize and reconnect. Users retained the pointer across the table and dialog. All 11 Plugins and 14 Notes 0.16.0 editor comparisons had zero differing pixels and zero writes by the observer.
- 54 panel tests, 46 web tests and 68 Python tests passed. The web build, TypeScript, mypy for the 23 presence modules, Ruff for the changed Python sources and the five graph checks passed. Changing the lifetime to 701 ms in isolated checks failed only the corresponding test in each suite. The unmodified protocol and relay passed.
- The local demo on port 3000 served the updated host. Users, Plugins and both Draft and Published views for Ledger and Payments returned HTTP 200. No installed plugin or existing note was migrated.

The standalone ERD still ends Follow on a pan. The separate [graphs plugin acceptance check in #77](https://github.com/bystrovmaxim/gnomon/issues/77) requires the new detach and Return behavior with real graph entities. These panel tests do not claim that result.

### Full document reload, 14 December 2026

The initial two-browser run failed at the first follower refresh. The new document requested a different binding while the old one still accounted for a follower in the header. A second regression held the first comparison pane until the user pressed Follow. The editor probe timed out before that panel had a listener.

On the isolated stand, seven scenarios passed. These covered desktop Users, a phone-width viewer, installed Notes 0.16.0, delayed side-by-side Users and Notes Published, the header and its notices, and socket loss with camera return. The reload cases used real document reloads in Chrome, including runs with a Yandex Browser leader. The tests compared the original and replacement attachments, checked the viewer's read-only messages, verified live pan and zoom and required exactly one Follow command. Users also covered History navigation and an independently refreshed copy. Reload after Stop stayed independent.

The 47 web tests, TypeScript, production build and five graph checks passed. Disabling handoff consumption in an isolated copy failed the new reload test alone. A same-origin request on port 3000 returned HTTP 200 for the Users page and the served client included the reload and editor-readiness changes. The primary service was left running.

### Return and the bottom row, 14 December 2026

Before the change, a 1120 × 840 window put the centre of Return at y = 768 and Zoom in at y = 811. Both now sit at y = 811 with 30 × 30 CSS pixel hit areas. In a 390 × 716 phone viewport both are 42 × 42 and centred at y = 681. The target icon is 16 × 16. In a narrow split the controls switch to the regular size together, with horizontal scrolling if the row still cannot fit.

Six browser cases passed on the isolated stand with `--toolbar`. They covered desktop and phone Users, Users comparison, installed Notes 0.16.0, phone Notes 0.17.0 and a Published comparison. The viewer resized between 320 and 1400 CSS pixels. The checks require equal control sizes and centre lines, and no intersection with Publish or other visible page actions. In a separate keyboard check, Enter restored the current camera on Users, Notes and both comparison panes.

The original layout failed by 43 CSS pixels. Changing the size in only one comparison pane failed by 6 CSS pixels. Restoring the old text metrics in an isolated browser failed the glyph check by 4 device pixels at 2×. The check uses solid strokes to exclude the background and rounded corners. All three symbols must have zero vertical offset.

An early cross-tab run stayed at 100% on Organization after the leader zoomed to 120%. Four traced repeats and subsequent desktop checks passed. The cause of that single observation remains unconfirmed. The 47 web tests, TypeScript, production build and five graph checks passed. The repository token scan went from 16 findings to 15, all present before this change. The main stand served the updated script and stylesheet without a plugin upgrade.

### Local notifications and the plugin reference, 14 December 2026

The previous stack restored three identical entries and retained a final period. With the new queue, three legacy sentences for Boris become one card. Rejoining before dismissal, reconnecting and reloading leave it open once. A fresh event after dismissal can appear again. Separate public IDs keep namesakes distinct. A panel cannot select a sender or inject markup.

On the isolated stand, Users passed `--header --reconnect` and `--take-lead`. Installed Notes 0.16.0 passed `--header --phone`. The browser check sent `panel.notify` directly from the mounted frame, including on the older installation. The same message with extra spaces and a terminal period produced one card in the sender’s tab. A sender override was rejected. Enter closed just the focused card. The main demo kept its existing Notes deployment and running backend. Older name-only events use the compatibility path until that process restarts.

The initial assertions caught the old terminal period, the missing actor ID and the unsupported message. The phase checks passed with 28 panel, 49 web and 31 backend tests, TypeScript, the isolated production build, token checks on the changed controls and five graph checks. The reference and tutorial checks passed 38 cases after refreshing two outdated quotes. The reference’s Python example ran against the template and its TSX example compiled with the supplied panel. Removing `useNotify`, `panel.notify` or `FollowGuard` in a temporary copy failed only the corresponding coverage check.

### Follow controls, silent exit and reload, 14 December 2026

On the running demo, Demo followed Boris in Users. Clicking the passive name left the session running. Stop opened its own confirmation and returned to the ordinary header without an end message. Both desktop buttons and the time control measured 28 CSS pixels high at the same top coordinate. The compact button and time control measured 34 CSS pixels on phones. The live check covered widths of 320, 360, 390, 521, 640, 761, 866 and 1120. The initial mobile button measured 44 pixels against 34 and the time label had zero width at 390. Both failed checks now pass.

The original end message failed the state test. A separate reload test reproduced a 48 CSS pixel camera error twice. The recorded shell reported a card before the canvas existed. The parent sent the leader’s x = −24 frame 27 ms before the panel reported its own x = 24, and never resent the unchanged frame. The parent now waits for the mounted document’s first camera report. Each side still accepts later scope confirmations from installed panels that suppress camera echoes.

All 49 targeted web tests, TypeScript, the token check on the changed controls and the isolated production build passed. Browser checks covered Users on desktop and phone, reconnection, Notes on a phone, handover, a Notes editor and full reloads. Delaying the first pane on Users and Notes Published preserved both camera origins and zoom levels exactly. Stop followed by reload remained independent.

## Phase 9 — Local verification, 14 December 2026

The local branch `feature/issue-76-presence-following` starts at `f4f5dfd6`. The [pull request checks](https://github.com/bystrovmaxim/gnomon/pull/134/checks) track each published revision.

### Phase audit

Each row lists the versions raised and graphs changed relative to the preceding phase. The audit checked the package headings and timestamps, component versions, Python and npm manifests, locks, the Notes passport and the panel's reported version. The core frontend and Notes frontend inherited older npm versions at the base. Each was aligned on its first change, in phases 2 and 3 respectively.

| Phase | Revision | Maxitor | Core frontend | Panel | SDK | Notes / frontend | Changed graphs |
|---|---|---|---|---|---|---|---|
| 1 | `5b7f406a` | — | — | — | — | — | — |
| 2 | `50a44a42` | 4.13.0 | 1.12.0 | — | — | — | Maxitor |
| 3 | `09c1f600` | 4.14.0 | 1.13.0 | 0.9.0 | 1.10.0 | 0.16.0 / 0.10.0 | Maxitor, Notes |
| 4 | `38ebf35d` | 4.15.0 | 1.14.0 | 0.10.0 | — | — | Maxitor |
| 5 | `a19f65e0` | 4.16.0 | 1.15.0 | 0.11.0 | — | 0.17.0 / 0.11.0 | Maxitor, Notes |
| 6 | `686d2ca7` | 4.17.0 | 1.16.0 | 0.12.0 | — | 0.18.0 / 0.12.0 | Maxitor |
| 7 | `fd9e5de7` | 4.18.0 | 1.17.0 | 0.13.0 | — | — | Maxitor |
| 8 | `6ce6e982` | 4.21.0 | 1.20.0 | 0.17.0 | 1.10.1 | — | Maxitor |
| 9 | This change | 4.21.1 | 1.20.1 | 0.17.1 | 1.10.2 | — | — |

Maxitor web moved to 1.28.3 with the first graph change in phase 2. Phase 1 passed script and icon checks. Isolated copies of phases 2–8 passed the affected Python and Node tests, frontend type checks and workspace lock checks. Rebuilding the five graphs reproduced the tracked files in every copy. The phase 9 results follow below.

### Release inventory

| Level | Base | Phase 9 | Cross-check |
|---|---|---|---|
| Maxitor | 4.12.1 | 4.21.1 | `pyproject.toml` and `uv.lock` |
| Core frontend | 1.11.1 | 1.20.1 | `version.toml`, package and npm lock |
| Maxitor web | 1.28.2 | 1.28.3 | Component version for the shared graph file |
| Panel | 0.8.0 | 0.17.1 | Package, `SHELL_VERSION` and both consumer locks |
| Plugin SDK | 1.9.0 | 1.10.2 | Python package, workspace lock and SDK major 1 |
| Notes template | 0.15.1 | 0.18.0 | Package, lock and passport with `requires.maxitor` set to `>=4.17,<5` |
| Notes frontend | 0.9.1 | 0.12.0 | Component version, package and npm lock |

`uv lock --check` passed. `maxitor plugin check packages/maxitor-plugin-template --core 4.21.1` reported `the plugin fits maxitor 4.21.1`. The exporter in `./update-graphs.sh` reproduced all five configured graphs without drift. `graph-builder check --config graph-builder.toml` accepted all five. Relative to the base the graph changes are in `packages/maxitor/maxitor-web/graph.json` and `packages/maxitor-plugin-template/graph.json`. No standalone viewer behavior changed in this step.

### Targeted checks

| Scope | Passed | Evidence |
|---|---:|---|
| Core | 98 | Presence, relay, Follow, the walkthrough, handover, record grants, gateway tokens and frame styles |
| SDK | 9 | Current write decision and navigation format |
| Notes | 19 | Signed organization requests, route coverage and all eight mutations |
| Panel | 56 | Windows, anchors, camera, shell, administration canvas, protocol and package version |
| Core frontend | 4 | Tab identity, reload and notices |
| Documentation | 45 | Public panel and SDK symbols, messages, backend routes, links, chapter index and exact source excerpts |

These 231 test cases exclude repeated runs and deliberate failures. Ruff and package boundaries passed. Mypy and Pylint checked 37 implementation modules with no findings. The core and Notes frontend type checks, isolated Next production build and token check passed. The first token check found 14 violations. The new regression exercises a phone container query and rejects an arbitrary breakpoint or an inline declaration with a hard-coded size or colour. Existing dependency warnings include the Starlette test client deprecation.

The [tutorial command](../../docs/plugins/tutorial/12-presence-and-following.md#run-the-same-write-in-both-tabs) passed all six cases. With the same login and title the following tab received HTTP 403, the independent tab received HTTP 200 and the following tab still received HTTP 403. Notes refused all eight write routes before acquiring a connection both during Follow and with the write service offline. A private test process that incorrectly locked the entire account failed only the independent-tab case. Allowing a write on loss of the service failed only the offline case, on the first database acquisition.

The first contract test accepted JSON `true` and `1.0` as version 1. Both now pause the visit, as do a string and an unknown version. A valid reply resumes the visit. An unverified record remains hidden while its page stays available. The gateway and SDK tests agree that a successful write decision is HTTP 200 with `{}`. A malformed decision denies the write. A separate WebSocket assertion verifies the published `jobTitle` alias and the absence of the dialog in an independent tab.

The [reference](../../docs/plugins/core-api.md) TSX sample type-checked and its Python example ran. Removing `useNotify`, `panel.notify`, `FollowGuard`, `follow-anchor` or `/api/v1/presence/plugin-write` one at a time from a temporary copy failed only the corresponding coverage check. The [responsibilities chapter](../../docs/plugins/responsibilities.md) and reference now distinguish automatic panel behavior from the owner’s write and record checks.

### Browser evidence on the local QA stand

The isolated stand on port 3076 used two authenticated browser sessions. The checks covered table edges, controls, dialogs, a stationary pause, phone pointers, selection, click rings, legends, navigation explanations, reconnect, F5 in Users and Notes, a delayed comparison pane and a silent Stop. Users reported a maximum table and tab discrepancy of 0 CSS px across pan, zoom and resize. The Notes 0.17.0 Published page passed the phone pointer check and the two-pane pointer check.

The pointer check initially targeted `revision:0` on a Notes 0.16.0 Draft. That version cannot grant an individual record. The relay withheld the pointer. This is a compatibility limit on the main demo, which remains on 0.16.0. No record fallback to raw coordinates was added. The Users invitation test uses the regular Users camera scenario. The `--forms` switch targets Notes Draft or Settings → Plugins.

| Strict window comparison | Browser pair | Crops | Differing pixels |
|---|---|---:|---:|
| Notes 0.16.0 | Chrome and Chrome | 14 | 0 |
| Notes 0.17.0 | Chrome and Chrome | 14 | 0 |
| Notes 0.18.0 | Yandex Browser and Chrome | 14 | 0 |
| Settings → Plugins | Chrome and Chrome | 11 | 0 |
| Settings → Plugins | Yandex Browser and Chrome | 11 | 0 |

The 64 crops used the same strict RGBA comparison described above. They cover focused fields, editing, clearing, scroll and window state changes. The viewer issued zero mutations in the form checks.

### Published verification

**T032.** The published implementation at `b5ef535b` passed the Vite build and all 109 layout modes on Chromium, Firefox and WebKit at both viewport sizes. The standalone ERD check moved the scene, zoomed and opened the UserEventChangeProfileSpecEntity card. The [walkthrough](quickstart.md) passed 34 two-session scenarios, including 64 strict image comparisons with zero differing pixels. Seven signed-in people exercised independent groups and a split. Both socket deliveries and visible pointers stayed inside each group. Revoking access left the observer on the last permitted page and a permitted visit resumed automatically.

A separate repeat used Chrome 158 on the Organization page with a 30-second warm-up and a two-minute measurement per case. The empty page measured 16.7 ms at p95. With 100 tabs and 100 moving pointers the frame interval was 16.7 ms at p95 and pointer latency was 69 ms at p95. With 1,000 tabs and ten moving pointers the values were 16.8 ms and 72 ms. Neither case disconnected. The original 33 ms target stayed in effect. The cause of the [earlier 33.4 ms result](#capacity) remains unknown.

**T036.** The [first run](https://github.com/bystrovmaxim/gnomon/actions/runs/49321671569) found the same failures on Python 3.12 and 3.14. The fixes separate the roster, Follow commands and viewer grants, keep the existing wire fields, align the Notes tests with its passport, and parse JSX when checking the layer prop. New benchmark databases use generated credentials. No thresholds or scanner exceptions changed.

The focused checks covered 104 core cases, nine plugin compatibility cases and 26 panel and Notes cases. Removing the camera sharing flag broke the restricted-visit test. Omitting the layer value broke only the administration placement assertion. Both passed after restoration.

The [latest checks](https://github.com/bystrovmaxim/gnomon/pull/134/checks) and the [PR verification record](https://github.com/bystrovmaxim/gnomon/pull/134) identify the exact revision for each result. GitHub Actions runs both Python suites, packaging, template compatibility and versions. Each pushed revision receives a separate browser run through `bash scripts/check_before_pr.sh`.

### Local regression check for the Plugins dialog, 14 December 2026

On `b514d263`, Yandex Browser and Chrome intermittently disagreed on 412 pixels in Settings → Plugins. The two edges of the release selector accounted for 20 and 104 pixels. The top border of Package URL accounted for the remaining 288. The control rectangles and the entered text matched. The dialog was 417.140625 CSS pixels high. Translating it by half its height resampled the painted edges.

The panel now centres the dialog during layout. The [form check](../../packages/maxitor/maxitor-core/web/scripts/follow-form-checks.mjs) compares the full crops and checks the focused field's opaque border against its CSS colour. On the old build, both browser pairs painted `rgb(152, 156, 164)` at the centre of the first focused border instead of `rgb(15, 23, 42)`. The new assertion failed even when the two crops matched. The comparison also rejected the saved 412-pixel discrepancy and a control pair differing by one unit in a single channel of one pixel.

The local QA build passed 68 comparisons at 1× and 68 at 2× with zero changed pixels. At each scale, Plugins passed 13 states each with Chrome and Yandex Browser leading a Chrome viewer. Notes passed 14 states per version, with Yandex Browser leading on 0.16.0 and 0.17.0 and Chrome on 0.18.0.

Twelve fresh Yandex Browser sessions ran the 13 Plugins states at 1×. All 156 pairs matched on the first capture. The main demo also passed all 13 Plugins comparisons at both scales with Yandex Browser leading Chrome.

### Focus ring at 2×, 14 December 2026

The published check on `60c6a8e4` exposed a second difference in Chrome at 2×. Seven pixels on the lower left curve of the SHA-256 field's focus ring changed by one colour level. The input already painted separately, but its surrounding border and shadow still repainted with the dialog.

A probe switched focus from a horizontally scrolled URL to the partial and complete checksum 24 times. On the original build, 24 of 128 pairs differed at those seven pixels. Giving the focused wrapper its own paint layer on both sides produced 128 identical pairs on the demo. The new layer assertion also failed on the original CSS. Both browser pairs then passed the 13 Plugins states at both scales on the QA build, with no differing pixels and no viewer writes.
